#!/usr/bin/env python3
"""Cases for the UserPromptSubmit hook that expands a short answer, such as
A, `approved`, `37.4 r` or `1 a 2 d`, into context naming what the answer
means and the approval-walk item it answers.

Each case runs the hook as a subprocess, its real stdin-to-stdout path, in a
scratch checkout this suite made, started through
nn-systems/general-tools/python-program-run-as-main-from-cached-bytecode-test-launcher.py so it is compiled
once; the case that runs it from outside the checkout starts it directly. The exit code is asserted on every case. The
hook must call no model: a fake `claude` first on PATH records each call and
exits 1, and the cases that assert no model call read its log.
"""

import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Before anything runs git: a GIT_DIR or similar variable inherited from the
# caller would otherwise send this suite's `git init` into another repository.
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().parents[4] / "scripts"
    / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

HOOK_SCRIPT = (Path(__file__).resolve().parents[1]
               / "walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py")
# Every case starts the hook; through this launcher its 1,900 lines are compiled once, not at every start.
HOOK_START = [sys.executable, str(Path(__file__).resolve().parents[3] / "general-tools"
                                  / "python-program-run-as-main-from-cached-bytecode-test-launcher.py"),
              str(HOOK_SCRIPT)]
SUITE_ROOT = Path(tempfile.mkdtemp(prefix="short-answer-expansion-hook-test-")).resolve()
WALK_NAME = "reboot-test-older-open-items-2026-10-15"
EXPANDED_RULE_ID_OPENING = "[rule walk-me-through-short-answer-expanded-into-instructions] "
NOT_SHOWN_RULE_ID_OPENING = "[rule walk-me-through-short-answer-to-item-not-shown-discarded] "
UNKNOWN_AUTHOR_RULE_ID_OPENING = "[rule walk-me-through-short-answer-discarded-because-prompt-author-unknown] "
CHECKOUT = HOOK_SCRIPT.parents[3]
CHECK = f"python3 {CHECKOUT}/nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py check"
ONE_ITEM_AT_A_TIME_LINE = (
    "Before each check run, if the minutes' last `#next_to_present` line does not name that item alone, add the "
    "line `#next_to_present item <number> of 9` for it, with its number, as the minutes' last line, because the "
    "walk-me-through skill has that line name one item, or one part such as `item 4.1 of 9`. Present the item "
    "that `close` names only after the last answer is recorded.")
failures = []


def load_module_by_path(name, path):
    specification = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


HOOK_MODULE = load_module_by_path("walk_me_through_short_answer_hook_under_test", HOOK_SCRIPT)
ATTENDANCE_CHECK = load_module_by_path(
    "agent_session_unattended_by_user_check__common",
    CHECKOUT / "nn-systems" / "general-tools" / "agent_session_unattended_by_user_check__common.py")
SETTLED_LINE = getattr(HOOK_MODULE, "WALK_ME_THROUGH_HOOK_INSTRUCTION_TO_AGENT_REWRITE_APPROVAL_WALK_ITEM_WHEN_DISCUSSION_FOUND_BETTER_WAY_LINE", "<the hook has no such line>")

# The hook must call no model, so the fake records each call and fails.
FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_CLAUDE_CALLS"], "a") as calls:
    calls.write(json.dumps({"argv": sys.argv[1:], "stdin": sys.stdin.read()}) + "\\n")
sys.exit(1)
"""
FAKE_BIN = SUITE_ROOT / "fake-bin"
FAKE_BIN.mkdir()
(FAKE_BIN / "claude").write_text(FAKE_CLAUDE)
(FAKE_BIN / "claude").chmod(0o755)
os.environ["PATH"] = f"{FAKE_BIN}{os.pathsep}{os.environ['PATH']}"

WALK_DOCUMENT = """# A walk

## Item 3 of 9: the opening sentence

The opening sentence changes.

#case_against none.

## Item 4 of 9: a filter

A filter would hide old rows. The strongest case against: old rows confuse readers.

**Recommendation: leave the filter out.**

## Items 5 and 6 of 9: two small corrections

Item 5 of 9 fixes a path. Recommendation: fix the path.

Item 6 of 9 drops a sentence; the sentence may still be needed. Recommendation: Y.
"""

# The line after the opening, outside an approval-walk, for each single answer.
NO_WALK_MEANINGS = {
    "A": "A means approve: the user agrees with your last recommendation or proposal. Do what it says.",
    "AO": "AO means approve as obvious: the user agrees with your last recommendation or proposal, and finds it obvious.",
    "Aa": "Aa means approve after an advisor check: the user agrees with your last recommendation or proposal, "
          "once the advisor has checked it.",
    "D": "D means disapprove: the user disagrees with your last recommendation or proposal. Do not act on it.",
    "Z": "Z means defer: postpone your last question or proposal and record it as a task.",
    "defer": "Z means defer: postpone your last question or proposal and record it as a task.",
    "later": "Z means defer: postpone your last question or proposal and record it as a task.",
    "R": "R asks to see your last question or proposal again: show it in full",
    "E": "E means explain: run the explain skill, ",
    "M": "M asks for more responses: the user wants to see every response he can give your last question",
    "more responses": "More responses asks for more responses: the user wants to see every response",
    "approved": "Approved means approve: the user agrees with your last recommendation or proposal.",
    "approve": "Approve means approve: the user agrees with your last recommendation or proposal.",
    "approve as obvious": "AO means approve as obvious: the user agrees with your last recommendation",
    "disapproved": "Disapproved means disapprove: the user disagrees with your last recommendation or proposal.",
    "disapprove": "Disapprove means disapprove: the user disagrees with your last recommendation or proposal.",
    "repeat": "Repeat asks to see your last question or proposal again: show it in full",
}


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


class OutputLines(list):
    """The hook's output lines, where a line the output lacks reads as "".

    The checks index into these lines; a plain list would raise IndexError on a missing line, which ends the
    suite with no FAIL naming the case and leaves every later case unrun."""

    def __getitem__(self, index):
        if isinstance(index, int) and not -len(self) <= index < len(self):
            return ""
        return super().__getitem__(index)



def is_at_most_the_own_words_message(result):
    """Whether the hook exited 0 with no stderr, and printed nothing or only its message for a reply in the user's
    own words, so that a crash, or a reply read as an answer, fails."""
    if result.returncode == 0 and not result.stderr and not result.stdout.strip():
        return True
    return is_only_the_own_words_message(result)


COPY_FAILED_RULE_OPENING = "[rule walk-me-through-user-message-copied-to-walk-minutes] "
COPY_FAILED_LATER_LINES = getattr(HOOK_MODULE, "WALK_ME_THROUGH_HOOK_INSTRUCTION_TO_AGENT_WHEN_USER_MESSAGE_NOT_COPIED_TO_WALK_MINUTES_LINES", ("",))[1:]
COPIED_LINE = re.compile(r"\n+#user_message_copied(?: needs_no_outcome)? [^\n]*")


def without_copy_failed_lines(lines):
    """lines with the hook's copy-failed message taken out, for cases about the answer's own message; the
    test_every_typed_message_* cases check that message."""
    return [line for line in lines if not line.startswith(COPY_FAILED_RULE_OPENING) and line not in COPY_FAILED_LATER_LINES]


def minutes_without_copied_lines(text):
    """The walk-minutes text with each line copying a user's message, and the blank line before it, taken out."""
    return COPIED_LINE.sub("", text)


class Case:
    """One case's own checkout and walk files."""

    counter = 0

    def __init__(self, next_to_present=None, document=WALK_DOCUMENT):
        Case.counter += 1
        self.path = os.environ["PATH"]
        self.checkout = SUITE_ROOT / f"case-{Case.counter}" / "checkout"
        self.calls = self.checkout.parent / "model-calls.jsonl"
        self.checkout.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        self.walk = self.checkout / "docs" / "walk"
        if next_to_present is not None:
            self.walk.mkdir(parents=True)
            self.minutes(f"#next_to_present {next_to_present}")
            if document is not None:
                (self.walk / f"{WALK_NAME}.md").write_text(document)

    def minutes(self, text, name=WALK_NAME):
        path = self.walk / f"{name}-minutes.md"
        path.write_text(f"# Minutes\n\n{text}\n")
        return path

    def transcript(self, *texts, records=()):
        """Write the transcript the payload names: records, then one assistant record per text, oldest first."""
        path = self.checkout.parent / "transcript.jsonl"
        lines = [*records, *({"type": "assistant", "timestamp": f"2026-11-13T20:{index:02}:00Z",
                              "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}
                             for index, text in enumerate(texts))]
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))
        return path

    def run(self, prompt=None, stdin_text=None, transcript_path=None, environment=None, process_cwd=None,
            prompt_id=None):
        """Run the hook. With no transcript_path, the transcript's one agent message shows the whole walk-document as
        it now stands, so the hook's check that the user saw the waiting item passes. process_cwd, by default the
        checkout, is the directory the hook process starts in, apart from the payload's cwd. prompt_id, when given,
        is the payload's."""
        if transcript_path is None:
            document = self.walk / f"{WALK_NAME}.md"
            transcript_path = self.transcript(document.read_text() if document.is_file() else "")
        payload = {"hook_event_name": "UserPromptSubmit", "session_id": "test-session",
                   "cwd": str(self.checkout), "prompt": prompt, "transcript_path": str(transcript_path),
                   **({"prompt_id": prompt_id} if prompt_id else {})}
        return subprocess.run(
            HOOK_START,
            input=json.dumps(payload) if stdin_text is None else stdin_text,
            capture_output=True, text=True, cwd=self.checkout if process_cwd is None else process_cwd,
            env={**ATTENDANCE_CHECK.environment_without_agent_session_attendance_variables(os.environ),
                 "PATH": self.path, "FAKE_CLAUDE_CALLS": str(self.calls), **(environment or {})})

    def model_calls(self):
        """The fake model's calls so far, oldest first, each as {"argv": ..., "stdin": ...}."""
        return [json.loads(line) for line in self.calls.read_text().splitlines()] if self.calls.is_file() else []

    def lines(self, prompt, transcript_path=None):
        """The additionalContext's lines, or None when the hook printed nothing or failed."""
        result = self.run(prompt, transcript_path=transcript_path)
        if result.returncode != 0 or not result.stdout.strip():
            return None
        output = json.loads(result.stdout)
        specific = output.get("hookSpecificOutput", {})
        if (set(output) != {"hookSpecificOutput"} or specific.get("hookEventName") != "UserPromptSubmit"
                or set(specific) != {"hookEventName", "additionalContext"}):
            return None
        context = specific["additionalContext"].replace(str(self.walk / f"{WALK_NAME}-minutes.md"), "<minutes>")
        lines = without_copy_failed_lines(context.split("\n"))
        # Most cases compare the answer's lines alone; the reply line every walk answer ends with is checked here.
        if lines[-1].startswith(USER_REPLY_LINE_OPENING):
            expected = USER_REPLY_LINE.format(reply=shlex.quote(" ".join(prompt.split())))
            check(f"{prompt!r} ends with the line giving check its reply", lines[-1] == expected,
                  f"{lines[-1]!r} != {expected!r}")
            lines = lines[:-1]
        # Most cases compare an answer's own lines; the cases named test_settled_line_* check this line.
        lines = [line for line in lines if line != SETTLED_LINE]
        return OutputLines(lines)


USER_REPLY_LINE = (
    "If you run the check step for this answer, give each run `--user-reply-as-typed {reply}`, the user's reply "
    "as he typed it, which check writes into the minutes beside the answer it counts as.")
USER_REPLY_LINE_OPENING = USER_REPLY_LINE.split("{")[0]


def test_a_walk_answer_ends_with_the_reply_quoted_for_check_and_none_does_without_a_walk():
    case = Case(next_to_present="item 4 of 9")
    for prompt, quoted in (("a", "a"), ("A, but it's \"small\"\n now", "'A, but it'\"'\"'s \"small\" now'")):
        result = case.run(prompt)
        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout else ""
        check(f"{prompt!r} on an open approval-walk ends with the --user-reply-as-typed line, the reply squeezed "
              "and quoted for the shell",
              result.returncode == 0 and context.split("\n")[-1] == USER_REPLY_LINE.format(reply=quoted),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = Case().run("a")
    check("an answer with no approval-walk open gets no --user-reply-as-typed line",
          result.returncode == 0 and result.stdout and "--user-reply-as-typed" not in result.stdout,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def unknown_line(item, problem, letter):
    return (f"The hook could not read the recommendation of {item}: {problem}. Read the recommendation in the "
            f"walk-document yourself. If you find it, act on {letter} as usual; if you cannot, ask the user "
            f"what he wants done before acting on {letter}.")


NO_RECOMMENDATION = "no line starting \"Recommendation:\""


def test_each_single_answer_in_either_case_with_or_without_a_period():
    case = Case()
    for answer, meaning in NO_WALK_MEANINGS.items():
        for prompt in (answer, answer.lower(), answer.upper(), answer + ".", f"  {answer.lower()}. \n"):
            lines = case.lines(prompt)
            check(f"{prompt!r} is expanded",
                  lines is not None
                  and lines[0] == EXPANDED_RULE_ID_OPENING + f"The user answered \"{prompt.strip().rstrip('.')}\"; no approval-walk is open."
                  and lines[1].startswith(meaning) and not any("which one" in line for line in lines),
                  f"lines {lines!r}")


def test_a_hyphen_between_the_letters_of_ao_o2_and_o3_is_read_as_that_letter():
    case = Case(next_to_present="item 4 of 9")
    for prompt, code, meaning in (
            ("A-O.", "AO", "AO means approve as obvious"), ("a-o", "AO", "AO means approve as obvious"),
            ("A - O", "AO", "AO means approve as obvious"), ("O-2", "O2", "O2 means the user approves option 2"),
            ("o - 3.", "O3", "O3 means the user approves option 3")):
        lines = case.lines(prompt)
        check(f"{prompt!r} is {code}",
              lines is not None
              and lines[0] == EXPANDED_RULE_ID_OPENING + f"The user answered \"{prompt.rstrip('.')}\" to item 4 of 9 of approval-walk {WALK_NAME}."
              and lines[1].startswith(meaning), f"lines {lines!r}")
    lines = case.lines("A-O, keep the old name")
    check("'A-O, keep the old name' is a rider on AO",
          lines is not None and lines[1] == "The user added to the answer: \"keep the old name\"."
          and any(line.startswith("AO means approve as obvious") for line in lines), f"lines {lines!r}")
    lines = Case(next_to_present="items 5 and 6 of 9").lines("5 a-o, 6 d")
    check("'5 a-o, 6 d' gives item 5 AO",
          lines is not None
          and lines[1] == "The answer gives each item it names its own letter: item 5 of 9: AO, item 6 of 9: D.",
          f"lines {lines!r}")
    for prompt in ("all a-o", "a-o to all"):
        lines = Case(next_to_present="items 5 and 6 of 9").lines(prompt)
        check(f"{prompt!r} is AO to all", lines is not None
              and lines[1].startswith(f"\"{prompt}\" means AO to every item now waiting"), f"lines {lines!r}")
    for prompt in ("a-ok", "A-OK.", "O-ring", "a-one", "a-o-k", "a o", "o-4", "5 a-ok"):
        result = case.run(prompt)
        check(f"the hyphenated word {prompt!r} is not read as an answer, so an open walk gets only the settled line",
              is_only_the_own_words_message(result),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
        result = Case().run(prompt)
        check(f"the hyphenated word {prompt!r} with no approval-walk prints nothing",
              result.returncode == 0 and result.stdout == "" and result.stderr == "",
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    lines = case.lines("a - other text")
    check("'a - other text' stays a rider on A", lines is not None
          and lines[1] == "The user added to the answer: \"other text\"."
          and any(line.startswith("A means approve") for line in lines), f"lines {lines!r}")


def is_only_the_own_words_message(result):
    """Whether the hook exited 0 and its context is the message for a reply in the user's own words, and no more.
    Output that is not JSON holding a context is a no, so the case is reported as a FAIL with its prompt."""
    if result.returncode != 0 or result.stderr or not result.stdout.strip():
        return False
    try:
        lines = without_copy_failed_lines(json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"].split("\n"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    return len(lines) == 2 and lines[0].startswith(OWN_WORDS_RULE_OPENING) and lines[1] == SETTLED_LINE


def test_retired_letters_o_and_other_prompts_print_nothing_with_no_walk_and_only_the_settled_line_on_one():
    case = Case(next_to_present="item 3 of 9")
    no_walk = Case()
    for prompt in ("y", "n", "N", "next", "c", "l", "L.", "1 l", "l, later", "Y.", "all o", "1 o2", "o4", "oo", "all y", "1 y 2 n", "5 n, 6 y", "y but quickly",
                   "yes", "a a", "aaa", "A..", "X", "", ".", "a lot of things to do", "I think a",
                   "4", "1a2d", "1 c", "1 ab", "explain", "repeater", "deferred", "aol"):
        result = no_walk.run(prompt)
        check(f"{prompt!r} with no approval-walk prints nothing",
              result.returncode == 0 and result.stdout == "" and result.stderr == "", (
                  f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}"))
        result = case.run(prompt)
        if prompt.strip():
            check(f"{prompt!r} while an item waits gets only the own-words message",
                  is_only_the_own_words_message(result),
                  f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
        else:
            check("an empty prompt while an item waits prints nothing",
                  result.returncode == 0 and result.stdout == "" and result.stderr == "",
                  f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


CLOSE_END = "then the close command it prints, and do what close prints; write nothing in the minutes by hand."


def writes_minutes_by_hand(lines):
    return any("write the answer in the minutes" in line for line in lines)


def test_a_on_an_open_walk_names_the_item_its_recommendation_and_the_check_step():
    case = Case(next_to_present="item 4 of 9 (awaiting answer)")
    lines = case.lines("a")
    check("A names the waiting item and its recommendation as written, and sends every A to the check step and close",
          lines == [EXPANDED_RULE_ID_OPENING + f"The user answered \"a\" to item 4 of 9 of approval-walk {WALK_NAME}.",
                    "A means approve: the user agrees with the recommendation of item 4 of 9 (leave the filter out). "
                    "Do what the recommendation says.",
                    f"Whether or not that makes a change, first run `{CHECK}`, {CLOSE_END}"], f"lines {lines!r}")
    lines = case.lines("Approved")
    check("approved is A", lines is not None and lines[1].startswith(
        "Approved means approve: the user agrees with the recommendation of item 4 of 9 (leave the filter out)."),
        f"lines {lines!r}")


def test_ao_runs_the_check_step_with_obvious():
    case = Case(next_to_present="item 4 of 9")
    for prompt in ("ao", "AO.", "approve as obvious", "Approve  as obvious"):
        lines = case.lines(prompt)
        check(f"{prompt!r} is AO and runs the check step with --obvious",
              lines is not None
              and lines[1].startswith("AO means approve as obvious: the user agrees with the recommendation of "
                                      "item 4 of 9 (leave the filter out), and finds the item obvious.")
              and f"Whether or not that makes a change, first run `{CHECK} --obvious`, which marks the answer, "
                  f"{CLOSE_END}" in lines
              and not writes_minutes_by_hand(lines), f"lines {lines!r}")
    lines = Case().lines("ao")
    check("AO with no approval-walk acts as for A",
          lines is not None and lines[1].endswith("so act exactly as for A."), f"lines {lines!r}")


SKILL_FILE = CHECKOUT / ".claude" / "skills" / "walk-me-through" / "SKILL.md"


def test_aa_in_any_mix_of_capitals_runs_the_check_step_with_after_advisor():
    case = Case(next_to_present="item 4 of 9")
    skill_lines = SKILL_FILE.read_text().split("\n")
    for prompt in ("aa", "AA", "aA", "Aa", "Aa."):
        lines = case.lines(prompt)
        check(f"{prompt!r} is Aa: it carries the skill's text for Aa and runs the check step with --after-advisor",
              lines is not None
              and lines[1].startswith("Aa means approve after an advisor check: the user agrees with the "
                                      "recommendation of item 4 of 9 (leave the filter out), once the advisor "
                                      "has checked it.")
              and lines[2].startswith("**Aa** approves after an advisor check.") and lines[2] in skill_lines
              and f"If the advisor's check leaves the approval standing, then whether or not it makes a change, "
                  f"first run `{CHECK} --after-advisor`, which marks the answer, {CLOSE_END}" in lines
              and not writes_minutes_by_hand(lines), f"lines {lines!r}")
    lines = Case().lines("aA")
    check("Aa with no approval-walk asks the advisor first, then acts as for A",
          lines is not None and lines[1].startswith("Aa means approve after an advisor check")
          and any("the six questions listed in the walk-me-through skill's section \"Advisor\"" in line
                  for line in lines)
          and lines[-1] == "Otherwise act exactly as for A.", f"lines {lines!r}")
    for prompt, meaning in (("a", "A means approve:"), ("AO", "AO means approve as obvious:")):
        lines = case.lines(prompt)
        check(f"{prompt!r} still means what it meant before Aa", lines is not None and lines[1].startswith(meaning),
              f"lines {lines!r}")


def test_d_does_the_alternative_after_the_check_step():
    case = Case(next_to_present="item 4 of 9")
    for prompt in ("d", "disapproved", "Disapprove"):
        lines = case.lines(prompt)
        word = prompt[:1].upper() + prompt[1:].lower()
        check(f"{prompt!r} disapproves and does the alternative after check --disapproved and close",
              lines is not None
              and lines[1] == (f"{word} means disapprove: the user disagrees with the recommendation of item 4 of 9 "
                               "(leave the filter out).")
              and lines[2] == ("If the item gives no single alternative, ask the user what he wants done instead, "
                               "and act on nothing yet.")
              and lines[3] == (f"Otherwise do the item's alternative; whether or not it makes a change, first run "
                               f"`{CHECK} --disapproved`, {CLOSE_END}"), f"lines {lines!r}")


def test_o_asks_for_option_2_and_option_3_paragraphs():
    case = Case(next_to_present="item 4 of 9")
    for prompt in ("o", "O."):
        lines = case.lines(prompt)
        check(f"{prompt!r} asks for two other options, written into the walk-document, without answering the item",
              lines is not None
              and lines[1] == ("O asks for other options: the user is not answering item 4 of 9 yet, and wants to "
                               "see it again with two other options beside your recommendation.")
              and any("\"Option 2:\", a simpler option, one that does the job with more code and less prompt "
                      "text and AI judgement" in line and "\"Option 3:\", a more creative option" in line
                      for line in lines)
              and any("how it differs from your recommendation, and its pluses and minuses" in line for line in lines)
              and ("Below the two paragraphs, add this line: \"Answer O2 or O3 to take that option; A still takes "
                   "the recommendation, and the other answers work as before.\"") in lines
              and lines[-1] == ("Then republish the item's page as its new version, and show the item again in full, "
                                "word for word as the walk-document has it.")
              and not any(line.startswith("The hook could not read") for line in lines), f"lines {lines!r}")
    lines = Case().lines("o")
    check("O with no approval-walk asks for the two options in the reply",
          lines is not None and lines[1].startswith("O asks for other options: the user is not answering your last")
          and lines[-1] == "End with this line: \"Answer O2 or O3 to take that option; A still takes the recommendation.\"",
          f"lines {lines!r}")


def test_o_with_a_condition_or_more_text():
    case = Case(next_to_present="item 4 of 9")
    for prompt, first in (("o if any are cheap", "The user set a condition on the answer: \"if any are cheap\"."),
                          ("O, only simple ones", "The user added to the answer: \"only simple ones\".")):
        lines = case.lines(prompt)
        check(f"{prompt!r} is O with its condition or added text",
              lines is not None and lines[1] == first
              and any(line.startswith("O asks for other options") for line in lines), f"lines {lines!r}")


MORE_RESPONSES = "AO approve as obvious · Aa approve after an advisor check · Z defer · E explain · O other options"


def test_m_shows_the_responses_the_closing_line_leaves_out_and_records_nothing():
    case = Case(next_to_present="item 4 of 9")
    for prompt in ("m", "M.", "more responses"):
        lines = case.lines(prompt)
        check(f"{prompt!r} on an open walk hands the agent the responses the closing line leaves out",
              lines is not None
              and lines[1].endswith("asks for more responses: the user is not answering item 4 of 9 yet, and wants "
                                    "to see the responses its closing line leaves out.")
              and lines[2].endswith(": " + MORE_RESPONSES)
              and not any(" check" in line and "--" in line for line in lines[:3]), f"lines {lines!r}")
    lines = Case().lines("m")
    check("M with no approval-walk shows every response but M, A and D included, since no closing line shows them",
          lines is not None and lines[-1].endswith(": A approve · AO approve as obvious · Aa approve after an advisor "
                                                   "check · D disapprove · Z defer · E explain · O other options"),
          f"lines {lines!r}")
    for prompt in ("m", "more responses"):
        result = case.run(prompt)
        check(f"{prompt!r} on an open walk gets no line about running the check step",
              result.returncode == 0 and result.stdout and "--user-reply-as-typed" not in result.stdout
              and "check step" not in result.stdout, f"stdout {result.stdout!r}")
    for prompt in ("more responses 4", "more responses item 4", "More responses 4."):
        result = case.run(prompt)
        check(f"{prompt!r} is not read as a numbered answer, so the hook exits 0 with at most its own-words message",
              is_at_most_the_own_words_message(result),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    several = Case(next_to_present="items 5 and 6 of 9")
    several.minutes("#item_page item 5 of 9 https://claude.ai/artifact/PageOfItem5\n\n"
                    "#item_page item 6 of 9 https://claude.ai/artifact/PageOfItem6\n\n"
                    "#next_to_present items 5 and 6 of 9")
    lines = several.lines("m")
    check("M on two waiting items hands the agent each item's own closing line",
          lines is not None and lines[2].endswith(": " + MORE_RESPONSES)
          and lines[3:5] == [
              "item 5 of 9's closing line: [Item 5 of 9, two small corrections]"
              "(https://claude.ai/artifact/PageOfItem5) · A approve · D disapprove · M more responses",
              "item 6 of 9's closing line: [Item 6 of 9, two small corrections]"
              "(https://claude.ai/artifact/PageOfItem6) · A approve · D disapprove · M more responses"],
          f"lines {lines!r}")
    several.minutes("#item_page item 5 of 9 https://claude.ai/artifact/PageOfItem5\n\n"
                    "#next_to_present items 5 and 6 of 9")
    lines = several.lines("m")
    check("M on two waiting items says to publish the one with no page, and gives its closing line to fill in",
          lines is not None and lines[3].startswith("item 5 of 9's closing line: ")
          and lines[4] == "The hook found no `#item_page` line for item 6 of 9 in the walk-minutes <minutes>."
          and "`#item_page item 6 of 9 <page link>`" in lines[5]
          and "`#item_page item 6 of 9 publish failed: <what the Artifact tool said>`" in lines[6]
          and lines[7].startswith("Then give this closing line for item 6 of 9 in your reply")
          and lines[7].endswith("[Item 6 of 9, two small corrections](<page link>) · A approve · D disapprove · "
                                "M more responses"), f"lines {lines!r}")
    check("every response is on the closing line or in M's list, once",
          sorted((LETTERS_AFTER_LINK + " · " + MORE_RESPONSES).split(" · "))
          == sorted(["A approve", "AO approve as obvious", "Aa approve after an advisor check", "D disapprove",
                     "Z defer", "E explain", "O other options", "M more responses"]))


def test_o2_and_o3_approve_an_option_through_the_check_step():
    case = Case(next_to_present="item 4 of 9")
    for prompt, option in (("o2", "2"), ("O3.", "3")):
        lines = case.lines(prompt)
        check(f"{prompt!r} approves option {option}, not the recommendation, through check --option {option}",
              lines is not None
              and lines[1] == (f"O{option} means the user approves option {option} of item 4 of 9: the paragraph "
                               f"\"Option {option}:\" in the walk-document, not your recommendation. Do what that "
                               "option says.")
              and f"If the item has no \"Option {option}:\" paragraph, ask the user what he means, and act on nothing yet." in lines
              and f"Whether or not the option makes a change, first run `{CHECK} --option {option}`, {CLOSE_END}" in lines
              and not writes_minutes_by_hand(lines),
              f"lines {lines!r}")
    lines = Case().lines("O2")
    check("O2 with no approval-walk approves option 2 of the last message, with a fast read first",
          lines is not None and lines[1].startswith("O2 means the user approves option 2 of your last message")
          and any("cold-read-fast-read.py --target <that file>" in line for line in lines), f"lines {lines!r}")
    lines = case.lines("o2 but keep it short")
    check("O2 with more text after it is a rider on O2",
          lines is not None and lines[1] == "The user added to the answer: \"but keep it short\"."
          and any(line.startswith("O2 means the user approves option 2") for line in lines), f"lines {lines!r}")


def test_a_shared_bold_count_with_no_line_per_item_gives_each_item_the_whole_unit():
    document = WALK_DOCUMENT + "\n**Items 8 and 9 of 9: two rows. Recommendation: keep both rows.**\n\nBoth rows stay.\n"
    lines = Case(next_to_present="item 8 of 9", document=document).lines("a")
    check("an item under a shared count with no line of its own reads the recommendation from the unit's first line",
          lines is not None and lines[1].startswith(
              "A means approve: the user agrees with the recommendation of item 8 of 9 (keep both rows)."),
          f"lines {lines!r}")


def test_lines_inside_code_are_neither_an_items_start_nor_its_recommendation():
    for shape, hidden in (("a ``` fence", "```\nItem 6 of 9: an example\nRecommendation: hidden.\n```"),
                          ("a ~~~ fence", "~~~\nItem 6 of 9: an example\nRecommendation: hidden.\n~~~"),
                          ("an indented code block", "    Item 6 of 9: an example\n    Recommendation: hidden."),
                          ("an HTML comment", "<!-- A drafter's note.\nItem 6 of 9: an example\nRecommendation: hidden.\n-->"),
                          ("an HTML comment inside a <div> block", "<div>\n<!-- A drafter's note.\nItem 6 of 9: an example\nRecommendation: hidden.\n-->\n</div>")):
        # The hidden recommendation comes last, since the last recommendation of an item is the one read.
        document = WALK_DOCUMENT.replace(
            "Item 5 of 9 fixes a path. Recommendation: fix the path.\n",
            f"Item 5 of 9 fixes a path.\n\nRecommendation: fix the path.\n\n{hidden}\n")
        lines = Case(next_to_present="item 5 of 9", document=document).lines("a")
        check(f"inside {shape}, a line opening with another item's count does not end the waiting item, and "
              "a recommendation line is not read",
              lines is not None and lines[1].startswith(
                  "A means approve: the user agrees with the recommendation of item 5 of 9 (fix the path)."),
              f"lines {lines!r}")


def test_a_code_span_holding_comment_text_outside_any_comment_stays_in_the_recommendation():
    # Only an HTML block, or a paragraph holding a real comment, has comments cut; a list or a plain paragraph
    # that only shows comment text in a code span keeps it.
    for shape, recommendation in (("a paragraph", "Recommendation: keep the `<!-- x -->` marker.\n"),
                                  ("a list item", "- Recommendation: keep the `<!-- x -->` marker.\n")):
        document = WALK_DOCUMENT.replace(
            "Item 5 of 9 fixes a path. Recommendation: fix the path.\n",
            f"Item 5 of 9 fixes a path.\n\n{recommendation}")
        lines = Case(next_to_present="item 5 of 9", document=document).lines("a")
        check(f"in {shape}, a code span with comment text is not cut from the recommendation",
              lines is not None and lines[1].startswith(
                  "A means approve: the user agrees with the recommendation of item 5 of 9 "
                  "(keep the `<!-- x -->` marker)."),
              f"lines {lines!r}")


def test_a_withdrawn_version_below_the_item_is_not_read_for_its_recommendation():
    # The withdrawn version comes last, since the last recommendation of an item is the one read.
    for level in ("###", "####"):
        document = WALK_DOCUMENT.replace(
            "**Recommendation: leave the filter out.**\n",
            "**Recommendation: leave the filter out.**\n\n"
            f"{level} Withdrawn version 1 of item 4\n\nThe filter's first draft.\n\n"
            "Recommendation: add the filter.\n")
        lines = Case(next_to_present="item 4 of 9", document=document).lines("a")
        check(f"a {level} Withdrawn heading ends the item, so the live version's recommendation is read",
              lines is not None and lines[1].startswith(
                  "A means approve: the user agrees with the recommendation of item 4 of 9 (leave the filter out)."),
              f"lines {lines!r}")
    document = WALK_DOCUMENT.replace("## Item 4 of 9: a filter", "## Item 4 of 9: a withdrawn filter")
    lines = Case(next_to_present="item 4 of 9", document=document).lines("a")
    check("an item's heading that says withdrawn after its count is still the item's start",
          lines is not None and lines[1].startswith(
              "A means approve: the user agrees with the recommendation of item 4 of 9 (leave the filter out)."),
          f"lines {lines!r}")
    document = WALK_DOCUMENT.replace(
        "**Recommendation: leave the filter out.**",
        "Withdrawn rows stay hidden either way.\n\n**Recommendation: leave the filter out.**")
    lines = Case(next_to_present="item 4 of 9", document=document).lines("a")
    check("a paragraph, not a heading, that opens with Withdrawn does not end the item",
          lines is not None and lines[1].startswith(
              "A means approve: the user agrees with the recommendation of item 4 of 9 (leave the filter out)."),
          f"lines {lines!r}")


def test_a_quoted_count_is_not_an_items_start_for_the_recommendation():
    document = WALK_DOCUMENT.replace(
        "Item 5 of 9 fixes a path. Recommendation: fix the path.\n",
        "Item 5 of 9 fixes a path.\n\n> Item 6 of 9: the user's earlier wording\n\nRecommendation: fix the path.\n")
    lines = Case(next_to_present="item 5 of 9", document=document).lines("a")
    check("a quoted line opening with another item's count does not end the waiting item",
          lines is not None and lines[1].startswith(
              "A means approve: the user agrees with the recommendation of item 5 of 9 (fix the path)."),
          f"lines {lines!r}")


def test_z_defer_and_later_defer():
    for prompt in ("Z", "defer", "Later."):
        lines = Case(next_to_present="item 4 of 9").lines(prompt)
        check(f"{prompt!r} moves the item as the skill says, then runs check --deferred and close",
              lines is not None and lines[1] == "Z means defer: move item 4 of 9 as the walk-me-through skill's sentence on Z says."
              and lines[2] == "Then run the check step with --deferred, then close, and do what close prints.",
              f"lines {lines!r}")


def test_walk_marker_read_as_the_stop_hook_reads_it():
    case = Case(next_to_present="item 3 of 9")
    case.minutes("#next_to_present: `items 5 and 6 of 9`")
    lines = case.lines("z")
    check("a colon and a code-span value are read as the Stop hook reads them",
          lines is not None
          and lines[0] == EXPANDED_RULE_ID_OPENING + f"The user answered \"z\" to items 5 and 6 of 9 of approval-walk {WALK_NAME}.",
          f"lines {lines!r}")


def test_no_open_walk():
    case = Case(next_to_present="item 3 of 9")
    case.minutes("#next_to_present item 3 of 9\n\n#next_to_present none, closed")
    case.minutes("No marker line here.", name="older-walk-2026-09-01")
    lines = case.lines("d")
    check("a closed approval-walk and minutes without a marker are not open",
          lines is not None and lines[0] == EXPANDED_RULE_ID_OPENING + "The user answered \"d\"; no approval-walk is open.",
          f"lines {lines!r}")


def test_an_item_without_a_recommendation_line_is_reported_for_a_ao_and_d():
    case = Case(next_to_present="item 3 of 9")
    for letter in ("A", "AO", "Aa", "D"):
        lines = case.lines(letter.lower())
        check(f"{letter} on an item with no recommendation says so and how to go on",
              lines is not None and unknown_line("item 3 of 9", NO_RECOMMENDATION, letter) in lines
              and not any("item 3 of 9 (" in line for line in lines), f"lines {lines!r}")
    for prompt in ("z", "e", "r, then go on"):
        lines = case.lines(prompt)
        check(f"{prompt!r} on an item with no recommendation is not reported",
              lines is not None and not any(line.startswith("The hook could not read") for line in lines),
              f"lines {lines!r}")


def test_an_item_whose_heading_m_differs_from_the_minutes_has_its_recommendation_read():
    document = WALK_DOCUMENT.replace("## Items 5 and 6 of 9", "## a case the walk missed\n\nRecommendation: add the "
                                     "filter after all.\n\n## Items 5 and 6 of 9")
    lines = Case(next_to_present="item 4 of 7", document=document).lines("a")
    check("A on an item whose heading says `of 9` under minutes that say `of 7` reads its recommendation, which the "
          "unnumbered item after it does not extend",
          lines is not None and "A means approve: the user agrees with the recommendation of item 4 of 7 (leave the "
                                "filter out). Do what the recommendation says." in lines
          and not any(line.startswith("The hook could not read") for line in lines)
          and not any("add the filter after all" in line for line in lines), f"lines {lines!r}")


def test_an_empty_recommendation_line_is_no_recommendation():
    document = WALK_DOCUMENT + "\n## Item 8 of 9: an unfinished item\n\nRecommendation:\n"
    lines = Case(next_to_present="item 8 of 9", document=document).lines("a")
    check("a `Recommendation:` line with nothing after it is reported as no recommendation",
          lines is not None and unknown_line("item 8 of 9", NO_RECOMMENDATION, "A") in lines
          and not any("item 8 of 9 (" in line for line in lines), f"lines {lines!r}")


def not_blocked(result):
    """Whether the hook exited 0 with output that holds no "decision" key, so it did not block the prompt."""
    return (result.returncode == 0 and bool(result.stdout.strip())
            and "decision" not in json.loads(result.stdout) and result.stderr == "")


def r_meaning_lines(word, item):
    """The lines R gives when the hook could not tell which item is waiting."""
    return [f"\"{word}\" asks to see {item} again: reply with only its closing line, as the walk-me-through skill "
            "writes it, with the link from the minutes' newest `#item_page` line for it, and wait for his answer.",
            "If that line records a failed publish, leave the link out of the closing line, keeping only its link "
            "text and what follows the link.",
            "If the minutes have no `#item_page` line for it, first publish the item and record the line, as the "
            "skill says."]


def r_lines(word, item, point=None, minutes=" <minutes>", count=None):
    """The lines R gives for an item the walk-minutes record no page for: publish it first, then the closing line;
    count is the item's running count in its `#item_page` and closing lines, item by default."""
    count = count or item
    label = "Item " + count[len("item "):] + (f", {point}" if point else "")
    return [f"\"{word}\" asks to see {item} again, and the hook found no `#item_page` line for it in the "
            f"walk-minutes{minutes}.",
            "If the walk-minutes hold none, publish the item as the walk-me-through skill says, and add to them the "
            f"line `#item_page {count} <page link>`, because the item's page is what shows the user the item in full.",
            f"If the publish fails, add the line `#item_page {count} publish failed: <what the Artifact tool said>` "
            "instead, and leave the link out of the closing line, keeping only its link text and what follows the "
            "link.",
            "Then reply with only the item's closing line, with the page's link in place of `<page link>`, or "
            f"without the link if the publish failed, and wait for his answer: [{label}](<page link>) · "
            f"{LETTERS_AFTER_LINK}"]


def numbered_r_lines(number, item, point=None, minutes=" <minutes>", count=None):
    return r_lines(f"{number} R", item, point, minutes, count)


def holds_in_order(lines, expected):
    """Whether lines hold expected as a run of consecutive lines."""
    return lines is not None and any(list(lines[index:index + len(expected)]) == expected
                                     for index in range(len(lines)))


def test_r_on_an_open_walk_goes_to_the_agent_and_does_not_block():
    case = Case(next_to_present="item 4 of 9")
    before = (case.walk / f"{WALK_NAME}-minutes.md").read_text()
    for prompt, word in (("r", "R"), ("R.", "R"), ("repeat", "Repeat"), ("Repeat", "Repeat")):
        result = case.run(prompt)
        lines = case.lines(prompt)
        check(f"{prompt!r} gives the agent additionalContext telling it to show the waiting item, and no decision",
              not_blocked(result) and lines is not None
              and lines[0] == EXPANDED_RULE_ID_OPENING + f"The user answered \"{prompt.rstrip('.')}\" to item 4 of 9 of approval-walk {WALK_NAME}."
              and lines[1:] == r_lines(word, "item 4 of 9", "a filter")
              and not any("leave the filter out" in line or "old rows" in line for line in lines),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    check("R records nothing in the minutes but its copy", minutes_without_copied_lines((case.walk / f"{WALK_NAME}-minutes.md").read_text()) == before)
    lines = Case(next_to_present="items 5 and 6 of 9").lines("r")
    check("R on items shown together and with no page tells the agent to publish each, in the one wording",
          lines is not None and lines[1:] == (r_lines("R", "item 5 of 9", "two small corrections")
                                              + r_lines("R", "item 6 of 9", "two small corrections")),
          f"lines {lines!r}")
    case = Case(next_to_present="item 3 of 9")
    case.minutes("#next_to_present item 3 of 9\n\n#next_to_present none, closed")
    lines = case.lines("r")
    check("R with only a closed approval-walk asks for the last question again",
          lines is not None and lines[0] == EXPANDED_RULE_ID_OPENING + "The user answered \"r\"; no approval-walk is open."
          and lines[1].startswith(NO_WALK_MEANINGS["R"]), f"lines {lines!r}")
    lines = Case(next_to_present="item 4 of 9").lines("r but shorter")
    check("R with more text after it goes to the agent as a rider",
          lines is not None and lines[1] == "The user added to the answer: \"but shorter\".", f"lines {lines!r}")


PAGE_1 = "https://claude.ai/artifact/PageOfItem4Old"
PAGE_2 = "https://claude.ai/artifact/PageOfItem4New"
LETTERS_AFTER_LINK = "A approve · D disapprove · M more responses"


def page_line(answer, item, closing_line):
    return (f"\"{answer}\" asks to see {item} again. Its page shows it in full, so reply with only this closing "
            f"line, word for word, and wait for his answer: {closing_line}")


def test_r_hands_the_agent_the_closing_line_of_the_items_newest_page():
    case = Case(next_to_present="item 4 of 9")
    minutes = case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n#item_page item 3 of 9 https://claude.ai/artifact/Three"
                           f"\n\n#item_page item 4 of 9 {PAGE_2}\n\n#next_to_present item 4 of 9")
    before = minutes.read_text()
    closing = f"[Item 4 of 9, a filter]({PAGE_2}) · {LETTERS_AFTER_LINK}"
    for prompt in ("r", "repeat"):
        result = case.run(prompt)
        lines = case.lines(prompt)
        check(f"{prompt!r} with a recorded page hands the agent the newest page's closing line, and no decision",
              not_blocked(result) and lines is not None
              and lines[1] == page_line(prompt[:1].upper() + prompt[1:], "item 4 of 9", closing)
              and not any(PAGE_1 in line for line in lines), f"lines {lines!r}")
    check("R with a page records nothing in the minutes but its copy", minutes_without_copied_lines(minutes.read_text()) == before)
    lines = case.lines("3 r")
    check("a numbered R hands the agent the closing line of the item it names",
          lines is not None and page_line("3 R", "item 3 of 9",
                                          f"[Item 3 of 9, the opening sentence](https://claude.ai/artifact/Three) · "
                                          f"{LETTERS_AFTER_LINK}") in lines, f"lines {lines!r}")


def test_r_on_an_item_with_no_page_tells_the_agent_to_publish_it_then_give_its_closing_line():
    case = Case(next_to_present="item 4 of 9")
    case.minutes(f"#item_page item 3 of 9 {PAGE_1}\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    check("R on an item the minutes record no page for tells the agent to publish it, then give its closing line",
          lines is not None and lines[1:] == r_lines("R", "item 4 of 9", "a filter"), f"lines {lines!r}")
    check("R on an item with no page never tells the agent to show the item in full instead",
          lines is not None and not any("show it in full" in line for line in lines), f"lines {lines!r}")
    lines = case.lines("4 r")
    check("a numbered R on an item with no page tells the agent to publish it, then give its closing line",
          holds_in_order(lines, numbered_r_lines(4, "item 4 of 9", "a filter")), f"lines {lines!r}")


def test_r_on_an_item_whose_publish_failed_hands_the_closing_line_without_its_link():
    case = Case(next_to_present="item 4 of 9")
    case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n#item_page item 4 of 9 publish failed: the Artifact tool "
                 "timed out\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    check("R on an item whose newest `#item_page` line records a failed publish hands the closing line without a link",
          lines is not None
          and lines[1:] == [page_line("R", "item 4 of 9", f"Item 4 of 9, a filter · {LETTERS_AFTER_LINK}")],
          f"lines {lines!r}")
    case.minutes("#item_page item 4 of 9 publish failed: the Artifact tool timed out\n\n"
                 f"#item_page item 4 of 9 {PAGE_2}\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    check("a page recorded after a failed publish gives the closing line its link again",
          lines is not None and lines[1:] == [
              page_line("R", "item 4 of 9", f"[Item 4 of 9, a filter]({PAGE_2}) · {LETTERS_AFTER_LINK}")],
          f"lines {lines!r}")
    case.minutes("#item_page item 4 of 9 publish failed:\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    check("a publish-failed line with no reason is not read, so the agent is told to publish the item",
          lines is not None and lines[1:] == r_lines("R", "item 4 of 9", "a filter"), f"lines {lines!r}")


def test_r_on_two_waiting_items_with_a_page_for_one_hands_its_closing_line_and_has_the_other_published():
    case = Case(next_to_present="items 5 and 6 of 9")
    case.minutes(f"#item_page item 5 of 9 {PAGE_1}\n\n#next_to_present items 5 and 6 of 9")
    lines = case.lines("r")
    closing = f"[Item 5 of 9, two small corrections]({PAGE_1}) · {LETTERS_AFTER_LINK}"
    check("R on items 5 and 6 with a page for item 5 alone hands item 5's closing line and has item 6 published",
          lines is not None and lines[1:] == [page_line("R", "item 5 of 9", closing)]
          + r_lines("R", "item 6 of 9", "two small corrections"), f"lines {lines!r}")


def test_r_ignores_an_item_page_line_in_code_or_a_comment_of_the_minutes():
    case = Case(next_to_present="item 4 of 9")
    case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n```\n#item_page item 4 of 9 https://claude.ai/artifact/Fenced\n"
                 "```\n\n<!--\n#item_page item 4 of 9 https://claude.ai/artifact/Commented\n-->\n\n"
                 "#next_to_present item 4 of 9")
    lines = case.lines("r")
    check("R reads the item's page from the minutes' prose, not from a fenced example or an HTML comment after it",
          lines is not None
          and lines[1] == page_line("R", "item 4 of 9", f"[Item 4 of 9, a filter]({PAGE_1}) · {LETTERS_AFTER_LINK}"),
          f"lines {lines!r}")


def test_r_closing_line_label_keeps_the_text_of_a_link_in_the_heading_and_drops_its_link():
    document = WALK_DOCUMENT.replace(
        "## Item 4 of 9: a filter",
        "## Item 4 of 9: a [filter](https://claude.ai/artifact/Design) for `old` rows \\[draft\\] <https://example.com/x>")
    case = Case(next_to_present="item 4 of 9", document=document)
    case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    closing = f"[Item 4 of 9, a filter for `old` rows \\[draft\\] https://example.com/x]({PAGE_1}) · {LETTERS_AFTER_LINK}"
    check("R's closing line holds no link inside its link, so the line stays clickable",
          lines is not None and lines[1] == page_line("R", "item 4 of 9", closing), f"lines {lines!r}")


DEFERRED_NOTE = "(deferred: moved to just before the summary item)"


def test_r_closing_line_point_leaves_out_a_deferred_items_heading_note():
    document = WALK_DOCUMENT.replace("## Item 4 of 9: a filter", f"## Item 4 of 9 {DEFERRED_NOTE}: a filter")
    case = Case(next_to_present="item 4 of 9", document=document)
    case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    closing = f"[Item 4 of 9, a filter]({PAGE_1}) · {LETTERS_AFTER_LINK}"
    check("R's closing line gives a deferred item's point without the note its heading carries, whose colon "
          "is not the count's",
          lines is not None and lines[1] == page_line("R", "item 4 of 9", closing), f"lines {lines!r}")


def test_the_finder_reads_a_heading_carrying_the_deferred_note_as_it_reads_one_without():
    specification = importlib.util.spec_from_file_location("item_finder", FINDER_MODULE_FILE)
    finder = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(finder)
    parser = finder.markdown_parser()
    check("the finder's note constant is the text the close step writes and these tests use",
          finder.APPROVAL_WALK_DEFERRED_ITEM_HEADING_NOTE_AFTER_RUNNING_COUNT == DEFERRED_NOTE)
    revised = (f"## Item 4 of 9: a filter\n\nRecommendation: old.\n\n"
               f"## Item 4 of 9 {DEFERRED_NOTE} (revised): a filter\n\nRecommendation: new.\n")
    spans = finder.item_unit_spans(revised, parser)
    check("a heading that says `revised` after the deferred note still replaces the earlier unit for its item",
          [(numbers, first) for numbers, _, _, first, _ in spans] == [(["4"], 4)], f"spans {spans!r}")
    bold = f"**Item 4 of 9 {DEFERRED_NOTE}**: a filter\n\nRecommendation: new.\n"
    check("a count with the deferred note in a bold paragraph still starts the item and is still its opening",
          [(numbers, total) for numbers, total, _, _, _ in finder.item_unit_spans(bold, parser)] == [(["4"], "9")]
          and finder.item_opening_lines(bold, parser) == {0: (["4"], "9")},
          f"{finder.item_unit_spans(bold, parser)!r} {finder.item_opening_lines(bold, parser)!r}")
    check("only the note and the space before it are taken out of a heading line",
          finder.approval_walk_item_heading_with_deferred_note_removed(f"## Item 4 of 9 {DEFERRED_NOTE}: a filter")
          == "## Item 4 of 9: a filter"
          and finder.approval_walk_item_heading_with_deferred_note_removed("## Item 4 of 9: a filter")
          == "## Item 4 of 9: a filter")


def shown_as(markdown, parser):
    """What the inline Markdown shows, as (type, content) pairs, with link tokens left out and the text on
    either side of a link joined."""
    shown = []
    for token in parser.parseInline(markdown)[0].children:
        if token.type in ("link_open", "link_close"):
            continue
        if token.type == "text" and shown and shown[-1][0] == "text":
            shown[-1] = ("text", shown[-1][1] + token.content)
        else:
            shown.append((token.type, token.content))
    return shown


def closing_line_for_heading_point(point):
    """The closing line R hands the agent for item 4 when its heading's point is the given Markdown."""
    case = Case(next_to_present="item 4 of 9",
                document=WALK_DOCUMENT.replace("## Item 4 of 9: a filter", f"## Item 4 of 9: {point}"))
    case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n#next_to_present item 4 of 9")
    lines = case.lines("r")
    prefix = page_line("R", "item 4 of 9", "")
    return lines[1][len(prefix):] if lines is not None and lines[1].startswith(prefix) else None


def check_closing_line_shows_the_point(name, point, expected_label):
    """Check the closing line is one link to the page, whose label shows what the heading's point shows."""
    specification = importlib.util.spec_from_file_location("item_finder", FINDER_MODULE_FILE)
    finder = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(finder)
    parser = finder.markdown_parser()
    closing = closing_line_for_heading_point(point)
    children = parser.parseInline(closing)[0].children if closing is not None else []
    types = [token.type for token in children]
    label = closing[1:closing.index(f"]({PAGE_1})")] if closing and f"]({PAGE_1})" in closing else ""
    check(name, closing == f"[Item 4 of 9, {expected_label}]({PAGE_1}) · {LETTERS_AFTER_LINK}"
          and types.count("link_open") == 1 and types[0] == "link_open" and children[0].attrGet("href") == PAGE_1
          and types.index("link_close") == len(types) - 2 and children[-1].content == f" · {LETTERS_AFTER_LINK}"
          and shown_as(label, parser) == shown_as(f"Item 4 of 9, {point}", parser),
          f"closing line {closing!r}")


def test_r_closing_line_label_keeps_a_code_span_that_starts_or_ends_with_a_backtick_or_a_space():
    check_closing_line_shows_the_point(
        "R's closing line keeps the padding of a code span whose content starts or ends with a backtick or a space",
        "a `` ]` `` mark, `` `a `` and `` ab` `` and `` `c` ``, `  d  ` spaces, and ` `",
        "a `` ]` `` mark, `` `a `` and `` ab` `` and `` `c` ``, `  d  ` spaces, and ` `")


def test_r_closing_line_label_keeps_entities_and_escapes_as_the_heading_shows_them():
    check_closing_line_shows_the_point(
        "R's closing line shows an escaped entity, an ampersand and an escaped asterisk as the heading shows them",
        "keep &amp;copy; and A & B, \\&amp; and \\* and &copy;",
        "keep \\&copy; and A \\& B, \\&amp; and \\* and ©")


def test_the_closing_line_letters_are_the_walk_skills():
    check("SKILL.md writes the closing line with the letters the hook hands the agent",
          f"](<page link>) · {LETTERS_AFTER_LINK}" in SKILL_FILE.read_text())


def test_r_on_a_next_to_present_line_that_names_no_item_tells_the_agent_to_show_what_it_names():
    lines = Case(next_to_present="the filter").lines("r")
    check("R when the `#next_to_present` line names no item still tells the agent, in the one wording, to show it",
          lines is not None and lines[1:] == r_meaning_lines(
              "R", "the item its minutes' `#next_to_present` line names, `the filter`,"), f"lines {lines!r}")


def test_r_whose_item_cannot_be_read_still_goes_to_the_agent():
    case = Case(next_to_present="item 7 of 9")
    result = case.run("r")
    lines = case.lines("r")
    check("R on item 7 of 9, which its walk-document holds no heading for, says why it cannot be read, then tells "
          "the agent to publish it",
          not_blocked(result) and lines is not None
          and lines[1].startswith("The hook could not read the text of item 7 of 9 from the walk-document ")
          and "would refuse to build the item's page: the `#next_to_present` line" in lines[1]
          and lines[2:] == r_lines("R", "item 7 of 9"), f"lines {lines!r}")
    case = Case(next_to_present="item 4 of 9", document=None)
    result = case.run("r")
    lines = case.lines("r")
    check("R on item 4 of 9, whose walk-document does not exist, tells the agent to publish it",
          not_blocked(result) and lines is not None and lines[1:] == r_lines("R", "item 4 of 9"), f"lines {lines!r}")


def test_numbered_answers():
    case = Case(next_to_present="items 5 and 6 of 9")
    lines = case.lines("5 a")
    check("a numbered answer that leaves an item open says so",
          lines is not None
          and lines[1] == "The answer gives each item it names its own letter: item 5 of 9: A."
          and lines[2].startswith("A agrees with the item's recommendation; AO does the same")
          and "The answer does not name item 6 of 9, so it stays open; say so in your reply." in lines,
          f"lines {lines!r}")
    text = " ".join(lines or [])
    check("a numbered answer names each letter's check flag, records one item at a time through close, sets "
          "the `#next_to_present` line to each item before its check, and stops at a refusal",
          all(flag in text for flag in ("AO does the same and marks the approval as obvious, with the flag --obvious",
                                        "alternative, with the flag --disapproved",
                                        "Z defers the item, with the flag --deferred"))
          and ("Record the answers one item at a time, in the order given: for each, run the check step with that "
               "answer's flag, then close, and do what close prints, before the next.") in text
          and ONE_ITEM_AT_A_TIME_LINE in text
          and ("If check or close refuses or fails, stop there and record none of the remaining answers: tell the "
               "user which answers were recorded and what was printed, and ask him how to go on.") in text
          and "makes a change waits for the check step" not in text, f"lines {lines!r}")
    for prompt, letters in (("5 d, 6 ao", ("D", "AO")), ("5d 6ao", ("D", "AO")), ("5 - a 6 - z", ("A", "Z")),
                            ("Item 5 AO; item 6 D", ("AO", "D"))):
        lines = case.lines(prompt)
        check(f"{prompt!r} names both items, each with its letter",
              lines is not None
              and lines[1] == ("The answer gives each item it names its own letter: "
                               f"item 5 of 9: {letters[0]}, item 6 of 9: {letters[1]}.")
              and "The answer names every item now waiting." in lines
              and not any(line.startswith("The hook could not read") for line in lines), f"lines {lines!r}")
    lines = Case(next_to_present="items 3 and 4 of 9").lines("3 a 4 d")
    check("a numbered A on an item with no recommendation is reported for that item only",
          lines is not None and unknown_line("item 3 of 9", NO_RECOMMENDATION, "A") in lines
          and not any("of item 4 of 9" in line for line in lines), f"lines {lines!r}")


ITEM_37_4_SECTION = """## Item 37.4 of 9: R with a number

R with a number shows that item. Recommendation: let the hook expand it."""
ITEM_38_SECTION = """## Item 38 of 9: a second numbered item

Recommendation: show it too."""
NUMBERED_R_DOCUMENT = WALK_DOCUMENT + "\n" + ITEM_37_4_SECTION + "\n\n" + ITEM_38_SECTION + "\n"


def test_numbered_r_alone_tells_the_agent_to_show_the_items_it_names_and_records_nothing():
    case = Case(next_to_present="item 4 of 9", document=NUMBERED_R_DOCUMENT)
    before = (case.walk / f"{WALK_NAME}-minutes.md").read_text()
    for prompt in ("37.4 r", "37.4 R.", "item 37.4 - r", "37.4r"):
        result = case.run(prompt)
        lines = case.lines(prompt)
        check(f"{prompt!r} tells the agent to show item 37.4, then name the waiting item, and nothing else",
              not_blocked(result) and lines is not None
              and lines[1:] == numbered_r_lines("37.4", "item 37.4 of 9", "R with a number")
              + ["Then end your message naming the item waiting for his answer, item 4 of 9."],
              f"lines {lines!r}")
    lines = case.lines("38 r, 37.4 r")
    check("'38 r, 37.4 r' tells the agent to show both items, and gives no line for recording an answer",
          lines is not None
          and lines[1:9] == (numbered_r_lines("38", "item 38 of 9", "a second numbered item")
                             + numbered_r_lines("37.4", "item 37.4 of 9", "R with a number"))
          and not any("check step" in line or "`#next_to_present`" in line for line in lines), f"lines {lines!r}")
    check("numbered R records nothing in the minutes but its copy", minutes_without_copied_lines((case.walk / f"{WALK_NAME}-minutes.md").read_text()) == before)


ITEM_37_53_SECTION = """## Item 37.53 of 9: an item numbered 37.53

Recommendation: show it."""


def test_repeat_and_an_item_number_is_read_as_that_number_and_r():
    case = Case(next_to_present="item 4 of 9",
                document=NUMBERED_R_DOCUMENT + "\n" + ITEM_37_53_SECTION + "\n")
    for prompt, number, point in (("repeat 37.4", "37.4", "R with a number"),
                                  ("Repeat 37.53.", "37.53", "an item numbered 37.53"),
                                  ("REPEAT item 37.4", "37.4", "R with a number")):
        lines = case.lines(prompt)
        check(f"{prompt!r} tells the agent to show that item, not the waiting item",
              lines is not None and lines[1:5] == numbered_r_lines(number, f"item {number} of 9", point),
              f"lines {lines!r}")
    result = case.run("repeat 99")
    check("'repeat 99' with no item 99 is a reply in the user's own words",
          is_only_the_own_words_message(result),
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_an_answer_word_and_an_item_number_is_read_as_that_numbered_answer():
    case = Case(next_to_present="items 5 and 6 of 9")
    for prompt, letter in (("approve 5", "A"), ("Approved item 5.", "A"), ("approve as obvious 5", "AO"),
                           ("disapprove 5", "D"), ("defer 5", "Z"), ("later 5", "Z")):
        lines = case.lines(prompt)
        check(f"{prompt!r} answers item 5 with {letter}, not the waiting items with a rider",
              lines is not None
              and lines[1] == f"The answer gives each item it names its own letter: item 5 of 9: {letter}."
              and "The answer does not name item 6 of 9, so it stays open; say so in your reply." in lines
              and not any(line.startswith("The user added to the answer") for line in lines), f"lines {lines!r}")


def test_an_answer_word_and_a_list_of_item_numbers_answers_each_when_each_names_an_item():
    case = Case(next_to_present="items 5 and 6 of 9")
    for prompt in ("approve 5 and 6", "approve 5, 6", "Approve items 5 and 6."):
        lines = case.lines(prompt)
        check(f"{prompt!r} gives items 5 and 6 each an A",
              lines is not None
              and lines[1] == "The answer gives each item it names its own letter: item 5 of 9: A, item 6 of 9: A."
              and not any(line.startswith("The user added to the answer") for line in lines), f"lines {lines!r}")
    lines = case.lines("repeat 5 6")
    check("'repeat 5 6' tells the agent to show items 5 and 6",
          lines is not None and lines[1:9] == (numbered_r_lines("5", "item 5 of 9", "two small corrections")
                                               + numbered_r_lines("6", "item 6 of 9", "two small corrections")),
          f"lines {lines!r}")
    for prompt in ("approve 5 and 99", "repeat 5 99", "approve 5 and 6 then more", "a, 5", "approve item 5 too", "defer, 5 and 6"):
        result = case.run(prompt)
        check(f"{prompt!r} is no short answer, so it gets only the own-words message",
              is_only_the_own_words_message(result),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    lines = case.lines("approve 7")
    check("'approve 7', one number that names an item not waiting, is refused",
          lines is not None and lines[1].startswith("The answer gives a letter to item 7 of 9, which is not waiting"),
          f"lines {lines!r}")
    for prompt, rest in (("Approve, first line\nsecond line", "first line\nsecond line"),
                         ("a, first line\nsecond line", "first line\nsecond line"),
                         ("REPEAT with context", "with context")):
        lines = case.lines(prompt)
        check(f"{prompt!r} is a rider whose added text is {rest!r}",
              lines is not None and f"The user added to the answer: \"{rest}\"." in "\n".join(lines),
              f"lines {lines!r}")
    lines = case.lines("approve, items are fine")
    check("added text that opens with a word starting with 'item' but no number is still a rider",
          lines is not None and lines[1] == "The user added to the answer: \"items are fine\".", f"lines {lines!r}")


def test_numbered_r_on_a_number_no_item_has_passes_the_prompt_through():
    for case, prompt in ((Case(next_to_present="item 4 of 9"), "37.4 r"),
                         (Case(next_to_present="items 5 and 6 of 9"), "5 a, 7 r")):
        result = case.run(prompt)
        check(f"{prompt!r} with no such item is a reply in the user's own words",
              is_only_the_own_words_message(result),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = Case().run("6 r")
    check("'6 r' with no approval-walk prints nothing",
          result.returncode == 0 and result.stdout == "" and result.stderr == "",
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_numbered_r_beside_other_numbered_answers():
    lines = Case(next_to_present="items 5 and 6 of 9").lines("5 a, 6 r")
    check("'5 a, 6 r' gives item 5 its A and tells the agent to show item 6",
          lines is not None
          and lines[1] == "The answer gives each item it names its own letter: item 5 of 9: A, item 6 of 9: R."
          and "R shows the item again" in lines[2]
          and holds_in_order(lines, numbered_r_lines("6", "item 6 of 9", "two small corrections"))
          and not any("item 5 of 9 again" in line for line in lines)
          and "Then end your message naming the item waiting for his answer, item 6 of 9." in lines,
          f"lines {lines!r}")
    lines = Case(next_to_present="items 5 and 6 of 9").lines("5 a, 6 d, 3 r")
    check("'5 a, 6 d, 3 r' shows item 3 and names no waiting item, because it answers both",
          lines is not None
          and any(line.startswith("\"3 R\" asks to see item 3 of 9 again") for line in lines)
          and not any(line.startswith("Then end your message naming") for line in lines), f"lines {lines!r}")
    lines = Case(next_to_present="items 5 and 6 of 9").lines("5 z, 6 r")
    check("'5 z, 6 r' tells the agent to show item 6 only",
          lines is not None and not any("\"5 R\"" in line for line in lines)
          and any(line.startswith("\"6 R\" asks to see item 6 of 9 again") for line in lines)
          and "Then end your message naming the item waiting for his answer, item 6 of 9." in lines,
          f"lines {lines!r}")


NOT_WAITING_LINES = [
    "Record nothing and act on none of the answer: each check run records one answer against the item the "
    "`#next_to_present` line names, and close then moves that line on to the next item, so a letter for "
    "another item, or a second letter for the same item, would be recorded against an item the user did not "
    "answer.",
    "Ask the user to answer item 5 of 9 with one letter; the other items come to him one at a time after it."]


def test_a_numbered_letter_other_than_r_for_an_item_not_waiting_is_refused():
    case = Case(next_to_present="item 5 of 9")
    for prompt, named in (("5 a, 7 d", "item 7 of 9, which is"), ("7 a", "item 7 of 9, which is"),
                          ("5 a 6 z 7 ao", "item 6 of 9, item 7 of 9, which are"), ("approve 5 and 6", "item 6 of 9, which is")):
        lines = case.lines(prompt)
        check(f"{prompt!r} with only item 5 waiting is refused whole, naming {named.split(', which')[0]}",
              lines is not None
              and lines[1] == (f"The answer gives a letter to {named} not waiting for an answer, and the minutes' "
                               "`#next_to_present` line names only item 5 of 9.")
              and lines[2:4] == NOT_WAITING_LINES and not any("`python3" in line for line in lines),
              f"lines {lines!r}")
    for prompt, problems in (
            ("5 a, 5 a", "gives item 5 of 9 more than one letter"),
            ("5 a 5 d", "gives item 5 of 9 more than one letter"),
            ("5 a, 7 d, 5 z", "gives a letter to item 7 of 9, which is not waiting for an answer and gives item 5 "
                              "of 9 more than one letter")):
        lines = case.lines(prompt)
        check(f"{prompt!r} with only item 5 waiting is refused whole, saying {problems!r}",
              lines is not None
              and lines[1] == (f"The answer {problems}, and the minutes' `#next_to_present` line names only "
                               "item 5 of 9.")
              and lines[2:4] == NOT_WAITING_LINES and not any("`python3" in line for line in lines),
              f"lines {lines!r}")
    lines = case.lines("5 a, 5 r")
    check("an R beside a letter for the same waiting item is not a second letter",
          lines is not None and lines[1] == "The answer gives each item it names its own letter: item 5 of 9: A, "
          "item 5 of 9: R.", f"lines {lines!r}")
    lines = case.lines("5 a, 6 r")
    check("an R for an item not waiting does not refuse the answer for the waiting item",
          lines is not None and lines[1] == "The answer gives each item it names its own letter: item 5 of 9: A, "
          "item 6 of 9: R.", f"lines {lines!r}")
    lines = Case(next_to_present="items 5 and 6 of 9").lines("5 a, 6 d")
    check("letters for every waiting item are not refused",
          lines is not None and lines[1].startswith("The answer gives each item it names its own letter:"),
          f"lines {lines!r}")


PARTS_DOCUMENT = """# A walk with parts

## Item 4 of 9: three wording fixes in one file

The fix changes three phrases in `docs/example.md`.

Part 1. "item close names" becomes "item that `close` names".
Part 2. "a walk" becomes "an approval-walk".

Part 3. "fast read" becomes "cold-read-fast-read".

Recommendation: make all three changes.

## Item 7 of 9: parts in separate paragraphs, one ending with a hard break

Part 1. drop a word.\\
Part 2.

Drop another.

Recommendation: drop both.

## Item 8 of 9: no parts

A plain item. Recommendation: keep it.
"""
def parts_different_letters_lines(flags):
    return [
        "Each part's letter does for that part what it does for a whole item: A approves the part's recommendation, "
        "so do what it says; AO does the same and marks the approval as obvious; D disapproves it, so do the "
        "part's alternative.",
        "If a part answered D gives no single alternative, ask the user what he wants done instead, and act on "
        "nothing yet.",
        f"Otherwise, whether or not the parts make a change, first run `{CHECK} {flags}`, which records each part's "
        "answer, then the close command it prints, and do what close prints; write nothing in the minutes by hand."]


def parts_deferred_beside_answered_lines(item="item 4 of 9"):
    return [
        "The check step cannot record this answer: `walk-me-through-answer-added-texts-cold-read-fast-read-check-and-"
        "close.py check --part-answer` takes A, AO or D for a part, because the walk-me-through skill does not say where an "
        "item goes in the walk when one of its parts is deferred and the others are answered.",
        "Record nothing and act on none of the parts.",
        "Tell the user that the walk-me-through check program cannot record a deferred part beside answered ones, "
        f"and ask him to answer every part of {item} with A, AO or D, to answer Z to the whole item, or to say how "
        "else to go on."]


def parts_unanswered_lines(missing, item="item 4 of 9"):
    return [
        f"The answer does not name {missing}, and the walk-me-through skill keeps an item open while a part is "
        f"unanswered, so record nothing in the minutes and act on none of the parts of {item}.",
        f"Ask the user to answer every part of {item} in one reply, the parts he has answered included, "
        "giving each part's number with its letter, as in `1 a 2 d`, because this hook reads each reply on its "
        "own, so a reply that names only the parts still missing would leave the others unanswered."]


def parts_read_line(pairs, item="item 4 of 9", last="3"):
    return (f"The numbers are the part numbers of {item}, which holds parts 1 to {last} of one fix, as the "
            f"walk-me-through skill lets an item do; the answer gives each part it names its own letter: {pairs}.")


def test_a_numbered_answer_within_the_waiting_items_parts_answers_the_parts():
    case = Case(next_to_present="item 4 of 9", document=PARTS_DOCUMENT)
    for prompt, pairs, flags in (
            ("1 a 2 d 3 a", "part 1: A, part 2: D, part 3: A", "--part-answer 1=A --part-answer 2=D --part-answer 3=A"),
            ("3 a, 1 ao, 2 a", "part 3: A, part 1: AO, part 2: A", "--part-answer 1=AO --part-answer 2=A --part-answer 3=A")):
        lines = case.lines(prompt)
        check(f"{prompt!r} on an item with parts 1 to 3 names each part's letter and gives the check command "
              "with one --part-answer flag per part, in part number order",
              lines is not None
              and lines[0] == EXPANDED_RULE_ID_OPENING + f"The user answered \"{prompt}\" to item 4 of 9 of approval-walk {WALK_NAME}."
              and lines[1:] == [parts_read_line(pairs)] + parts_different_letters_lines(flags), f"lines {lines!r}")
    lines = case.lines("1 a 2 d")
    check("'1 a 2 d' on an item with parts 1 to 3 leaves part 3 unanswered, so nothing is recorded, though the "
          "letters differ",
          lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: D")]
          + parts_unanswered_lines("part 3"), f"lines {lines!r}")
    for prompt, pairs in (("1 a 2 z 3 a", "part 1: A, part 2: Z, part 3: A"),
                          ("1 z 2 z 3 d", "part 1: Z, part 2: Z, part 3: D")):
        lines = case.lines(prompt)
        check(f"{prompt!r} defers a part beside answered ones, which check cannot record, so nothing is recorded",
              lines is not None and lines[1:] == [parts_read_line(pairs)] + parts_deferred_beside_answered_lines(),
              f"lines {lines!r}")
    lines = case.lines("1 a 2 d 3 a 2 r")
    check("R on a part beside different letters for every part shows the item again and still gives the command",
          lines is not None and lines[1:] == [
              parts_read_line("part 1: A, part 2: D, part 3: A, part 2: R"),
              *numbered_r_lines("2", "item 4 of 9", "three wording fixes in one file")]
          + parts_different_letters_lines("--part-answer 1=A --part-answer 2=D --part-answer 3=A"),
          f"lines {lines!r}")
    lines = case.lines("1 a 2 a")
    check("'1 a 2 a' leaves part 3 unanswered, so the item stays open and nothing is recorded",
          lines is not None and lines[1:] == [
              parts_read_line("part 1: A, part 2: A"),
              "The answer does not name part 3, and the walk-me-through skill keeps an item open while a part is "
              "unanswered, so record nothing in the minutes and act on none of the parts of item 4 of 9.",
              "Ask the user to answer every part of item 4 of 9 in one reply, the parts he has answered included, "
              "giving each part's number with its letter, as in `1 a 2 d`, because this hook reads each reply on its "
              "own, so a reply that names only the parts still missing would leave the others unanswered."],
          f"lines {lines!r}")
    for prompt, letter, flag in (("1 a 2 a 3 a", "A", " check`"), ("approve 1, 2 and 3", "A", " check`"),
                                 ("1 d 2 d 3 d", "D", " check --disapproved`")):
        lines = case.lines(prompt)
        check(f"{prompt!r} gives every part {letter}, so it is {letter} to the whole item, with that letter's "
              "check command",
              lines is not None and lines[1] == parts_read_line(", ".join(f"part {n}: {letter}" for n in "123"))
              and lines[2] == (f"Every part has the answer {letter}, so the answer is {letter} to the whole of item 4 "
                               "of 9, and means what the lines below say.")
              and lines[3].startswith(f"{letter} means ") and "(make all three changes)" in lines[3]
              and any(flag in line for line in lines[4:]), f"lines {lines!r}")
    lines = case.lines("1 z 2 z 3 z")
    check("'1 z 2 z 3 z' gives every part Z, so it is Z to the whole item, not a part deferred beside answered ones",
          lines is not None and lines[1:] == [
              parts_read_line("part 1: Z, part 2: Z, part 3: Z"),
              "Every part has the answer Z, so the answer is Z to the whole of item 4 of 9, and means what the lines "
              "below say.",
              "Z means defer: move item 4 of 9 as the walk-me-through skill's sentence on Z says.",
              "Then run the check step with --deferred, then close, and do what close prints."], f"lines {lines!r}")
    lines = case.lines("1 a 1 d 2 a 3 a")
    check("a part given two letters is refused whole",
          lines is not None and lines[1:] == [
              "The answer gives part 1 of item 4 of 9 more than one letter.",
              "Record nothing and act on none of the answer, because the letters for that part contradict each other.",
              "Ask the user to answer every part of item 4 of 9 again, giving each part's number once with its "
              "letter, as in `1 a 2 d`."],
          f"lines {lines!r}")
    lines = case.lines("2 r")
    check("R on a part has the waiting item published and its closing line given, and records nothing",
          lines is not None and lines[1:] == [
              parts_read_line("part 2: R"), *numbered_r_lines("2", "item 4 of 9", "three wording fixes in one file")],
          f"lines {lines!r}")
    lines = Case(next_to_present="item 7 of 9", document=PARTS_DOCUMENT).lines("1 a 2 d")
    check("a `Part 2.` line after a hard break, with nothing after its period, is read as a part",
          lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: D", "item 7 of 9", "2")]
          + parts_different_letters_lines("--part-answer 1=A --part-answer 2=D"), f"lines {lines!r}")


def test_numbers_are_item_numbers_when_the_waiting_item_has_no_parts_or_a_number_falls_outside_them():
    for next_to_present, prompt, named in (
            ("item 8 of 9", "1 a 2 d", "item 1 of 9, item 2 of 9, which are"),
            ("item 4 of 9", "1 a 6 d", "item 1 of 9, item 6 of 9, which are"),
            ("item 4 of 9", "1 a 2.1 d", "item 1 of 9, item 2.1 of 9, which are"),
            ("item 4 of 9", "1 a 2 z", None)):
        lines = Case(next_to_present=next_to_present, document=PARTS_DOCUMENT).lines(prompt)
        if named is None:
            check(f"{prompt!r} on an item with parts reads Z on a part as a part's letter",
                  lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: Z")]
                  + parts_unanswered_lines("part 3"),
                  f"lines {lines!r}")
            continue
        check(f"{prompt!r} while {next_to_present} waits is read as item numbers and refused as today",
              lines is not None
              and lines[1] == (f"The answer gives a letter to {named} not waiting for an answer, and the minutes' "
                               f"`#next_to_present` line names only {next_to_present}."), f"lines {lines!r}")
    own_number_document = PARTS_DOCUMENT.replace("## Item 4 of 9:", "## Item 2 of 9:")
    case = Case(next_to_present="item 2 of 9", document=own_number_document)
    for prompt in ("2 a", "item 2 a", "approve item 2", "approve 2"):
        lines = case.lines(prompt)
        check(f"{prompt!r} while item 2, with parts 1 to 3, waits is A to item 2, not to its part 2",
              lines is not None
              and lines[1] == "The answer gives each item it names its own letter: item 2 of 9: A.", f"lines {lines!r}")
    lines = case.lines("1 a 2 d")
    check("'1 a 2 d' while item 2, with parts 1 to 3, waits still answers its parts",
          lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: D", "item 2 of 9")]
          + parts_unanswered_lines("part 3", "item 2 of 9"), f"lines {lines!r}")
    lines = Case(next_to_present="item 4 of 9", document=PARTS_DOCUMENT).lines("item 1 a item 2 d")
    check("an answer that says `item` names items, not parts",
          lines is not None and lines[1].startswith("The answer gives a letter to item 1 of 9, item 2 of 9"),
          f"lines {lines!r}")
    lines = Case(next_to_present="items 4 and 7 of 9", document=PARTS_DOCUMENT).lines("1 a 2 d")
    check("with two items with parts waiting, numbers stay item numbers",
          lines is not None and lines[1].startswith("The answer gives a letter to item 1 of 9, item 2 of 9"),
          f"lines {lines!r}")


def test_part_numbers_are_read_only_from_part_n_lines_of_top_level_paragraphs_outside_code_and_as_a_run_from_1():
    for name, body, prompt in (
            ("plain numbered lines", "1. one\n2. two", "1 a 2 d"),
            ("bold parts", "**Part 1.** one\n\n**Part 2:** two", "1 a 2 d"),
            ("bold parts with underscores", "__Part 1__ one\n\n__Part 2__ two", "1 a 2 d"),
            ("heading parts", "### Part 1\n\none\n\n### Part 2\n\ntwo", "1 a 2 d"),
            ("parts with a colon", "Part 1: one\nPart 2: two", "1 a 2 d"),
            ("parts in lower case", "part 1. one\npart 2. two", "1 a 2 d"),
            ("parts inside a fenced code block", "```\nPart 1. one\nPart 2. two\n```", "1 a 2 d"),
            ("parts in a nested list", "- a list\n  Part 1. one\n  Part 2. two", "1 a 2 d"),
            ("parts in a quotation", "> Part 1. one\n> Part 2. two", "1 a 2 d"),
            ("parts not at a line's start", "*x*Part 1. one\n`x`Part 2. two", "1 a 2 d"),
            ("parts inside code spans that open their lines", "`Part 1. one`\n`Part 2. two`", "1 a 2 d"),
            ("a single part", "Part 1. only one", "1 a"),
            ("parts that do not start at 1", "Part 2. two\nPart 3. three", "2 a 3 d"),
            ("more than five parts", "\n".join(f"Part {n}. x" for n in range(1, 7)), "1 a 2 d"),
            ("a decimal after Part", "Part 1.5 litres\nPart 2.5 litres", "1 a 2 d")):
        document = f"## Item 4 of 9: no real parts\n\n{body}\n\nRecommendation: keep it.\n"
        lines = Case(next_to_present="item 4 of 9", document=document).lines(prompt)
        first = prompt.split()[0]
        check(f"{name} are not parts, so {prompt!r} is read as item numbers",
              lines is not None and lines[1].startswith(f"The answer gives a letter to item {first} of 9"),
              f"lines {lines!r}")


def test_a_part_n_line_inside_a_multiline_code_span_is_not_a_part():
    body = "Part 1. one `code that runs\nPart 3. on` here.\nPart 2. two"
    document = f"## Item 4 of 9: two real parts\n\n{body}\n\nRecommendation: keep it.\n"
    case = Case(next_to_present="item 4 of 9", document=document)
    lines = case.lines("1 a 2 d")
    check("`Part 1.` and `Part 2.` lines outside a code span are parts 1 and 2",
          lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: D", last="2")]
          + parts_different_letters_lines("--part-answer 1=A --part-answer 2=D"), f"lines {lines!r}")
    lines = case.lines("1 a 2 d 3 a")
    check("a `Part 3.` line inside a multiline code span is no part, so '1 a 2 d 3 a' is read as item numbers",
          lines is not None and lines[1].startswith("The answer gives a letter to item 1 of 9"), f"lines {lines!r}")


def test_parts_in_a_paragraph_that_runs_up_to_the_next_items_heading_are_read():
    document = ("## Item 4 of 9: parts last\n\nRecommendation: keep it.\n\nPart 1. one\nPart 2. two\n"
                "## Item 5 of 9: next\n\nRecommendation: do five.\n")
    lines = Case(next_to_present="item 4 of 9", document=document).lines("1 a 2 d")
    check("a parts paragraph with no blank line before the next item's heading still gives the item its parts",
          lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: D", last="2")]
          + parts_different_letters_lines("--part-answer 1=A --part-answer 2=D"), f"lines {lines!r}")


def test_parts_in_an_items_opening_paragraph_under_a_shared_heading_are_that_items_alone():
    document = shared_heading_document("**Item 5: the path.** Recommendation: fix the path.\n\n"
                                       "**Item 6: the sentence.**\nPart 1. one\nPart 2. two\n\n"
                                       "Recommendation: drop it.\n")
    lines = Case(next_to_present="item 6 of 9", document=document).lines("1 a 2 d")
    check("`Part N.` lines in item 6's opening paragraph are item 6's parts",
          lines is not None and lines[1:] == [parts_read_line("part 1: A, part 2: D", "item 6 of 9", "2")]
          + parts_different_letters_lines("--part-answer 1=A --part-answer 2=D"), f"lines {lines!r}")
    lines = Case(next_to_present="item 5 of 9", document=document).lines("1 a 2 d")
    check("`Part N.` lines in item 6's opening paragraph are not parts of item 5, which comes before it",
          lines is not None and lines[1].startswith("The answer gives a letter to item 1 of 9"), f"lines {lines!r}")


def test_a_withdrawn_version_under_a_shared_heading_ends_only_its_own_item():
    withdrawn = "#### Withdrawn version 1 of item 5\n\nThe first path.\n\nRecommendation: add the filter.\n\n"
    layouts = {
        "with openings": shared_heading_document("**Item 5: the path.** Recommendation: fix the path.\n\n" + withdrawn
                                                 + "**Item 6: the sentence.** Recommendation: drop it.\n"),
    }
    for layout, document in layouts.items():
        for number, recommendation in (("5", "fix the path"), ("6", "drop it")):
            lines = Case(next_to_present=f"item {number} of 9", document=document).lines("a")
            check(f"under a shared heading {layout}, a Withdrawn version of item 5 ends only item 5, so item {number} "
                  "reads its own live recommendation",
                  lines is not None and lines[1].startswith(
                      f"A means approve: the user agrees with the recommendation of item {number} of 9 ({recommendation})."),
                  f"lines {lines!r}")
    document = shared_heading_document("Both items share one recommendation. Recommendation: do both.\n\n" + withdrawn)
    lines = Case(next_to_present="item 6 of 9", document=document).lines("a")
    check("under a shared heading whose items have no openings, a Withdrawn heading ends the unit's text",
          lines is not None and lines[1].startswith(
              "A means approve: the user agrees with the recommendation of item 6 of 9 (do both)."), f"lines {lines!r}")
    for heading, withdrawn_labels in (
            ("#### Withdrawn version 1 of item 6", "**Item 6: the old sentence.** Recommendation: keep it.\n"),
            ("#### Withdrawn version 1 of items 5 and 6",
             "**Item 5: the old path.** Recommendation: keep it.\n\n"
             "**Item 6: the old sentence.** Recommendation: keep it.\n")):
        document = shared_heading_document(
            "**Item 5: the path.** Recommendation: fix the path.\n\nThe sentence. Recommendation: drop it.\n\n"
            + heading + "\n\n" + withdrawn_labels)
        lines = Case(next_to_present="item 6 of 9", document=document).lines("a")
        check(f"under a shared heading, every label of a Withdrawn version below `{heading}` that names an item the "
              "heading names is no live item's opening, so item 6 gets no recommendation and the line saying why, "
              "never the withdrawn one",
              lines is not None
              and lines[1] == "A means approve: the user agrees with the recommendation of item 6 of 9. "
                              "Do what the recommendation says."
              and not any("keep it" in line for line in lines)
              and any("because item 6 has no opening it reads" in line for line in lines),
              f"lines {lines!r}")
    document = shared_heading_document(
        "**Item 5: the path.** Recommendation: fix the path.\n\n#### Withdrawn version 1\n\n"
        "The old path. Recommendation: move it.\n\n**Item 6: the sentence.** Recommendation: drop it.\n")
    for number, recommendation in (("5", "fix the path"), ("6", "drop it")):
        lines = Case(next_to_present=f"item {number} of 9", document=document).lines("a")
        check(f"under a shared heading, a Withdrawn heading that names no item drops no label, so item {number} "
              "reads its own live recommendation",
              lines is not None and lines[1].startswith(
                  f"A means approve: the user agrees with the recommendation of item {number} of 9 ({recommendation})."),
              f"lines {lines!r}")


def test_an_item_with_no_opening_below_another_items_withdrawn_version_reads_no_recommendation():
    withdrawn = "#### Withdrawn version 1 of item 5\n\nThe first path.\n\nRecommendation: add the filter.\n\n"
    document = shared_heading_document("**Item 5: the path.** Recommendation: fix the path.\n\n" + withdrawn
                                       + "The sentence. Recommendation: drop it.\n")
    lines = Case(next_to_present="item 6 of 9", document=document).lines("a")
    check("under a shared heading, item 6 with no opening below item 5's Withdrawn version gets no recommendation "
          "and the line saying why, never item 5's",
          lines is not None
          and lines[1] == "A means approve: the user agrees with the recommendation of item 6 of 9. "
                          "Do what the recommendation says."
          and not any("fix the path" in line for line in lines)
          and any("because item 6 has no opening it reads" in line for line in lines),
          f"lines {lines!r}")


def test_a_label_below_consecutive_withdrawn_headings_naming_an_item_either_names_is_no_opening():
    specification = importlib.util.spec_from_file_location("item_finder", FINDER_MODULE_FILE)
    finder = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(finder)
    # A live label sits above its item's Withdrawn version, so below that version it is withdrawn text, even past
    # another item's Withdrawn heading.
    document = "\n\n".join((
        "## Items 5 and 6 of 9: the path and the sentence",
        "**Item 5: the path.** Recommendation: fix the path.", "**Item 6: the sentence.** Recommendation: drop it.",
        "#### Withdrawn version 1 of item 5", "The first path.", "#### Withdrawn version 1 of item 6",
        "**Item 5: the old path.** Recommendation: keep it.\n"))
    openings = finder.item_opening_lines(document, finder.markdown_parser())
    check("a label of item 5 below Withdrawn headings of item 5 and then item 6 is no opening",
          openings == {2: (["5"], None), 4: (["6"], None), 6: ([], None), 10: ([], None)}, f"openings {openings!r}")


def test_a_later_unit_that_names_a_withdrawn_item_again_reads_its_live_label():
    specification = importlib.util.spec_from_file_location("item_finder", FINDER_MODULE_FILE)
    finder = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(finder)
    parser = finder.markdown_parser()
    # A heading's count is no opening of item_opening_lines; a paragraph's is.
    for start, revised, count_opening in (
            ("a paragraph", "**Items 6 and 7 of 9 revised: the sentence and the link**", {8: (["6", "7"], "9")}),
            ("a heading", "## Items 6 and 7 of 9 revised: the sentence and the link", {})):
        document = "\n\n".join((
            "## Item 6 of 9: the sentence", "The sentence.", "#### Withdrawn version 1 of item 6",
            "**Item 6: the old sentence.** Recommendation: keep it.", revised,
            "**Item 6: the sentence.** Recommendation: reword it.",
            "**Item 7: the link.** Recommendation: fix the link.\n"))
        openings = finder.item_opening_lines(document, parser)
        units = finder.item_unit_spans(document, parser)
        ranges = [finder.approval_walk_item_line_range_within_heading_shared_by_several_items(
            openings, first, end, "6", numbers, total) for numbers, total, _, first, end in units]
        check(f"a unit started by {start} after a Withdrawn version of item 6 ends the Withdrawn version, so its "
              "live `**Item 6:` label is item 6's opening and item 6's lines stop before item 7's",
              openings == {4: ([], None), **count_opening, 10: (["6"], None), 12: (["7"], None)}
              and units == [(["6", "7"], "9", None, 8, 14)] and ranges == [(10, 12)],
              f"openings {openings!r}, units {units!r}, ranges {ranges!r}")
        lines = Case(next_to_present="item 6 of 9", document=document).lines("a")
        check(f"after a unit started by {start} names item 6 again, A on item 6 reads its live recommendation",
              lines is not None and lines[1].startswith(
                  "A means approve: the user agrees with the recommendation of item 6 of 9 (reword it)."),
              f"lines {lines!r}")


def test_numbered_r_whose_walk_document_or_marker_cannot_be_read_still_goes_to_the_agent():
    for case, problem in ((Case(next_to_present="item 4 of 9", document=None), "no walk-document"),
                          (Case(next_to_present="paused until rewritten"), "a marker naming no item")):
        lines = case.lines("4 r")
        check(f"'4 r' with {problem} tells the agent to show item 4, instead of printing nothing",
              lines is not None and any(line.startswith("\"4 R\" asks to see item 4") for line in lines),
              f"lines {lines!r}")


def test_r_with_no_walk_total_gives_counts_with_an_m_placeholder():
    lines = Case(next_to_present="item 4", document=None).lines("r") or []
    check("R on an item whose walk total the hook cannot read gives the `#item_page` line with `of <M>`",
          any("`#item_page item 4 of <M> <page link>`" in line for line in lines)
          and any("`#item_page item 4 of <M> publish failed: <what the Artifact tool said>`" in line for line in lines),
          f"lines {lines!r}")
    check("R on an item whose walk total the hook cannot read gives the closing line with `of <M>`",
          any(line.endswith(f"[Item 4 of <M>](<page link>) · {LETTERS_AFTER_LINK}") for line in lines),
          f"lines {lines!r}")


def test_numbered_r_reads_the_walk_in_the_payloads_cwd_not_the_hooks_own():
    case = Case(next_to_present="item 4 of 9", document=NUMBERED_R_DOCUMENT)
    result = case.run("37.4 r", process_cwd=SUITE_ROOT)
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if not_blocked(result) else ""
    check("'37.4 r' run from outside the checkout still finds item 37.4 in the payload's cwd",
          context.startswith(EXPANDED_RULE_ID_OPENING + f"The user answered \"37.4 r\" to item 4 of 9 of approval-walk {WALK_NAME}.\n"
                             + "\n".join(numbered_r_lines("37.4", "item 37.4 of 9", "R with a number",
                                                           f" {case.walk / (WALK_NAME + '-minutes.md')}"))),
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_numbered_r_on_unreadable_minutes_expands_and_says_so():
    case = Case(next_to_present="item 3 of 9")
    (case.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 3 of 9 \xff\xfe\n")
    lines = case.lines("6 r")
    check("'6 r' on minutes that cannot be read names the failure and still says to show item 6",
          lines is not None
          and "reading the approval-walk state failed: UnicodeDecodeError" in lines[0]
          and holds_in_order(lines, numbered_r_lines("6", "item 6", minutes="", count="item 6 of <M>"))
          and not any("check step" in line for line in lines), f"lines {lines!r}")


def test_all_a_and_all_ao():
    case = Case(next_to_present="items 5 and 6 of 9")
    for prompt in ("all a", "A to all."):
        lines = case.lines(prompt)
        check(f"{prompt!r} approves every waiting item",
              lines is not None
              and lines[1] == (f"\"{prompt.rstrip('.')}\" means A to every item now waiting, items 5 and 6 of 9: the "
                               "user agrees with each one's recommendation. Do what each recommends. For each item, "
                               "whether or not it makes a change, run the check step, then close, and do what close "
                               "prints; write nothing in the minutes by hand but the `#next_to_present` lines below.")
              and lines[2] == ONE_ITEM_AT_A_TIME_LINE, f"lines {lines!r}")
    for prompt in ("all ao", "ao to all"):
        lines = case.lines(prompt)
        check(f"{prompt!r} approves every waiting item as obvious",
              lines is not None and lines[1].startswith(f"\"{prompt}\" means AO to every item now waiting")
              and lines[1].endswith("For each item, whether or not it makes a change, run the check step (with "
                                    "--obvious for `all ao`), then close, and do what close prints; write nothing in "
                                    "the minutes by hand but the `#next_to_present` lines below.")
              and lines[2] == ONE_ITEM_AT_A_TIME_LINE, f"lines {lines!r}")
    for prompt in ("all a", "all ao"):
        lines = Case().lines(prompt)
        check(f"{prompt} with no approval-walk acts on each open recommendation, with the single approval's fast "
              "reads printed beside it",
              lines is not None and lines[1].startswith(f"\"{prompt}\" means the user agrees with every recommendation")
              and lines[1].endswith("as the lines below say for a single approval.")
              and "that text" not in lines[1]
              and any(line.startswith("If that makes a change, first save each text the change adds that has not had "
                                      "a fast read to a scratch file, run `python3 ") for line in lines[2:])
              and any(line.startswith("If a fast read prints a line opening FAILED") for line in lines[2:]),
              f"lines {lines!r}")
    lines = Case(next_to_present="items 3 and 4 of 9").lines("all a")
    check("all a over an item with no recommendation reports that item",
          lines is not None and unknown_line("item 3 of 9", NO_RECOMMENDATION, "A") in lines, f"lines {lines!r}")


def test_condition_and_rider():
    case = Case(next_to_present="item 4 of 9")
    lines = case.lines("A if the prose has been cold read fast")
    check("a letter with `if` puts the condition first",
          lines is not None
          and lines[1] == "The user set a condition on the answer: \"if the prose has been cold read fast\"."
          and lines[2] == "Meet the condition before you record or act on the answer."
          and any(line.startswith("A means approve: the user agrees with the recommendation of item 4 of 9")
                  for line in lines), f"lines {lines!r}")
    lines = case.lines("ao after a fast read")
    check("AO with `after` is a condition too",
          lines is not None and lines[1] == "The user set a condition on the answer: \"after a fast read\"."
          and any(line.startswith("AO means approve as obvious") for line in lines), f"lines {lines!r}")
    for prompt, rest, meaning in (
            ("A but will need careful instructional wording.", "but will need careful instructional wording.",
             "A means approve"),
            ("d and r", "and r", "D means disapprove"), ("ao, keep the old name", "keep the old name", "AO means"),
            ("aa, keep the old name", "keep the old name", "Aa means approve after an advisor check"),
            ("z - later", "later", "Z means defer"), ("approved next", "next", "Approved means approve"),
            ("approve as obvious, thanks", "thanks", "AO means")):
        lines = case.lines(prompt)
        check(f"{prompt!r} applies the answer, then the rest",
              lines is not None and lines[1] == f"The user added to the answer: \"{rest}\"."
              and lines[2] == ("Act on the answer as the lines below say, then make what he added the next item, as the "
                               "walk-me-through skill says.")
              and lines[3] == "If what he added contradicts or limits the answer, ask him which he means before acting on either."
              and lines[4] == "The answer itself means:"
              and any(line.startswith(meaning) for line in lines), f"lines {lines!r}")


def test_added_words_with_no_walk_or_an_unknown_walk_are_not_made_a_walk_item():
    next_item = ("Act on the answer as the lines below say, then make what he added the next item, as the "
                 "walk-me-through skill says.")
    lines = Case().lines("A, and also rename the flag")
    check("with no approval-walk open, added words are acted on or recorded as a task, not made a walk item",
          lines is not None and lines[0].endswith("no approval-walk is open.")
          and lines[1] == "The user added to the answer: \"and also rename the flag\"."
          and lines[2] == "Act on the answer as the lines below say, then act on what he added."
          and "If what he added cannot be done this turn, record it as a task." in lines
          and next_item not in lines, f"lines {lines!r}")
    case = Case(next_to_present="item 3 of 9")
    (case.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 3 of 9 \xff\xfe\n")
    lines = case.lines("A, and also rename the flag")
    walk_open, no_walk = (lines.index("If an approval-walk is open:"), lines.index("If no approval-walk is open:")) \
        if lines is not None and "If an approval-walk is open:" in lines and "If no approval-walk is open:" in lines else (None, None)
    check("when the walk state cannot be read, the next-item line is only under the open-walk branch",
          walk_open is not None and walk_open < no_walk
          and next_item in lines[walk_open:no_walk] and next_item not in lines[:walk_open] + lines[no_walk:]
          and "Act on the answer as the lines below say, then act on what he added." in lines[no_walk:]
          and "If what he added cannot be done this turn, record it as a task." in lines[no_walk:], f"lines {lines!r}")

def test_e_points_at_the_explain_skill():
    lines = Case(next_to_present="item 3 of 9").lines("e")
    explain = CHECKOUT / ".claude" / "skills" / "explain" / "SKILL.md"
    check("E runs the explain skill on the waiting item",
          lines is not None and lines[1] == f"E means explain: run the explain skill, {explain}, on item 3 of 9."
          and explain.is_file(), f"lines {lines!r}")


def test_named_programs_exist():
    for path in (CHECK.split()[1], f"{CHECKOUT}/nn-systems/cold-read/cold-read-fast-read.py"):
        check(f"the program the hook names, {path}, exists", Path(path).is_file())
    lines = Case().lines("a")
    check("A with no approval-walk names the fast-read program by its path",
          lines is not None and f"run `python3 {CHECKOUT}/nn-systems/cold-read/cold-read-fast-read.py --target "
                                "<that file>`, and apply the findings that hold." in lines[2], f"lines {lines!r}")


def reply_arguments(case, prompt):
    """The --user-reply-as-typed flag and its value from the last line the hook gives for the prompt."""
    context = json.loads(case.run(prompt).stdout)["hookSpecificOutput"]["additionalContext"]
    return shlex.split(context.split("\n")[-1].split("`")[1])


def test_each_check_command_the_hook_names_runs_on_the_real_program():
    """The command is run as the hook prints it, with the reply flag its last line gives, plus --counts-log,
    so no test line reaches the log-store. Item 3 has no `#new` line, so no fast read, and no model, is
    called."""
    for prompt, word in (("a", "approved #case_against_none ("), ("ao", "approved #approved_obvious #case_against_none ("),
                         ("aa", "approved #approved_after_advisor #case_against_none ("),
                         ("o2", "approved option 2 #case_against_none ("), ("o3", "approved option 3 #case_against_none (")):
        case = Case(next_to_present="item 3 of 9")
        lines = case.lines(prompt) or []
        commands = [line.split("`")[1] for line in lines if "`python3 " in line and " check" in line]
        if not commands:
            check(f"the hook names a check command for {prompt!r}", False, f"lines {lines!r}")
            continue
        result = subprocess.run(commands[0].split() + reply_arguments(case, prompt)
                                + ["--counts-log", str(case.checkout.parent / "counts.tsv")],
                                capture_output=True, text=True, cwd=case.checkout)
        minutes = (case.walk / f"{WALK_NAME}-minutes.md").read_text()
        check(f"the check command the hook names for {prompt!r} runs and records the answer and his reply",
              result.returncode == 0 and result.stdout.startswith("no proposed text marked")
              and f"item 3 of 9: the user answered {word}" in minutes
              and f') in his words "`{prompt}`", which makes its change.' in minutes,
              f"command {commands[0]!r}, exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    case = Case(next_to_present="item 3 of 9")
    lines = case.lines("d") or []
    commands = [line.split("`")[1] for line in lines if "`python3 " in line and " check" in line]
    result = subprocess.run((commands or ["false"])[0].split() + reply_arguments(case, "d")
                            + ["--counts-log", str(case.checkout.parent / "c.tsv")],
                            capture_output=True, text=True, cwd=case.checkout)
    check("the check command the hook names for 'd' runs and records the answer as disapproved",
          result.returncode == 0 and "item 3 of 9: the user answered disapproved #case_against_none ("
          in (case.walk / f"{WALK_NAME}-minutes.md").read_text(), f"lines {lines!r}, stdout {result.stdout!r}")
    # Z's text names the check step and its flag, not the whole command.
    case = Case(next_to_present="item 3 of 9")
    lines = case.lines("z") or []
    result = subprocess.run(CHECK.strip("`").split() + ["--deferred", "--counts-log", str(case.checkout.parent / "z.tsv")]
                            + reply_arguments(case, "z"),
                            capture_output=True, text=True, cwd=case.checkout)
    check("Z's text names --deferred, and the check step run with it records the answer as deferred",
          any("--deferred" in line for line in lines) and result.returncode == 0
          and "item 3 of 9: the user answered deferred #case_against_none (" in (case.walk / f"{WALK_NAME}-minutes.md").read_text(),
          f"lines {lines!r}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_unreadable_minutes_still_expand_and_say_so():
    case = Case(next_to_present="item 3 of 9")
    (case.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 3 of 9 \xff\xfe\n")
    lines = case.lines("d")
    check("minutes that cannot be read still give both branches and name the failure",
          lines is not None
          and lines[0].startswith(EXPANDED_RULE_ID_OPENING + "The user answered \"d\"; the hook could not tell whether an approval-walk "
                                  "is open, because reading the approval-walk state failed: UnicodeDecodeError")
          and lines[1].startswith("Find out yourself: the last `#next_to_present` line in each of the checkout's")
          and "If an approval-walk is open:" in lines and "If no approval-walk is open:" in lines
          and any(line.startswith("D means disapprove: the user disagrees with your last") for line in lines),
          f"lines {lines!r}")


def test_two_unclosed_approval_walks_are_reported_naming_both():
    case = Case(next_to_present="item 3 of 9")
    second = case.minutes("#next_to_present item 5 of 9\n#approval_walk_paused stop order", name="a-second-walk")
    lines = case.lines("a")
    check("with two unclosed approval-walks the hook takes neither and names both walk-minutes files",
          lines is not None
          and lines[0].startswith(EXPANDED_RULE_ID_OPENING + "The user answered \"a\"; the hook could not tell whether an approval-walk "
                                  "is open, because reading the approval-walk state failed: "
                                  "MoreThanOneUnclosedApprovalWalk")
          and re.search(rf"/docs/walk/{second.name}, (<minutes>|\S*/docs/walk/{WALK_NAME}-minutes\.md)'\)", lines[0])
          and "If an approval-walk is open:" in lines, f"lines {lines!r}")


def test_missing_walk_document_is_reported_for_a():
    case = Case(next_to_present="item 4 of 9", document=None)
    lines = case.lines("a")
    check("a walk-document that is missing leaves an A uncounted, saying why, before anything else",
          lines is not None and lines[1].startswith(
              f"{ANSWER_DISCARDED}: it could not read the text of item 4 of 9 from the walk-document, so it cannot "
              "check that a message showed the item. Why it could not read the text: the "
              "walk-document ")
          and lines[1].endswith(" does not exist.")
          and lines[2:] == item_text_unreadable_instructions(case.walk / f"{WALK_NAME}.md"),
          f"lines {lines!r}")
    case.minutes(f"#item_page item 4 of 9 {PAGE_1}\n\n#next_to_present item 4 of 9")
    lines = case.lines("a")
    check("a walk-document that is missing, for an item whose minutes record its page, ends the refusal with the "
          "item's closing line itself",
          lines is not None and lines[2:] == item_text_unreadable_instructions(
              case.walk / f"{WALK_NAME}.md", f"[Item 4 of 9]({PAGE_1}) · {LETTERS_AFTER_LINK}"),
          f"lines {lines!r}")
    lines = case.lines("z")
    check("a walk-document that is missing is reported before acting on Z, which the check does not cover",
          lines is not None and lines[1].startswith("Z means defer"), f"lines {lines!r}")


ANSWER_DISCARDED = "The hook discarded this answer, and does not keep it for later"
CLOSING_LINE_NAMED = ("the item's closing line, the walk-me-through skill's line that links the item's page and lists "
                      "the answers")


def item_text_unreadable_instructions(path, closing_line=None):
    """The lines after the first of an ITEM_TEXT_UNREADABLE refusal naming path, the file to change, or none."""
    closing = f"this closing line: {closing_line}" if closing_line else CLOSING_LINE_NAMED
    where = f", in {path}" if path else ""
    return ["Record nothing in the walk-minutes and act on none of the answer.",
            f"Make the change that the reason above names{where}. Then show the user the item's current text in "
            f"full, so that he can type his answer again, and end that message with {closing}"]


def test_an_item_with_no_heading_leaves_the_reason_to_name_the_file():
    case = Case(next_to_present="item 7 of 9", document=SHOWN_DOCUMENT)
    lines = case.lines("a")
    check("a waiting item the walk-document has no heading for leaves an A uncounted, and the reason, not a path the "
          "hook picks, says what to change", lines is not None and "Why it could not read the text: the "
          "`#next_to_present` line, `item 7 of 9`, its walk-document has no heading `Item 7`" in lines[1]
          and lines[2:] == item_text_unreadable_instructions(None), f"lines {lines!r}")
SHOWN_ITEM = """## Item 4 of 9: a filter

#approval_walk_item_in_category_fix_next

#approval_walk_item_first_entered 2026-11-12

A filter would hide old rows, as [the rows page](file:///Volumes/nedhome/rows.md) shows.

#new Hide rows older than a year.

**Recommendation: leave the filter out.**
"""
SHOWN_DOCUMENT = "# A walk\n\n" + SHOWN_ITEM + """
## Item 5 of 9: the next item

Recommendation: do the next thing.
"""
# What the hook hands the agent for SHOWN_ITEM: no tag lines, and the heading as the walk-document has it.
SHOWN_ITEM_TEXT = """## Item 4 of 9: a filter

A filter would hide old rows, as [the rows page](file:///Volumes/nedhome/rows.md) shows.

#new Hide rows older than a year.

**Recommendation: leave the filter out.**"""
ITEM_4_CLOSING_LINE = f"[Item 4 of 9, a filter](https://claude.ai/artifact/x) · {LETTERS_AFTER_LINK}"


def not_shown_lines(answer, reason):
    return [NOT_SHOWN_RULE_ID_OPENING + f"The user answered \"{answer}\" to item 4 of 9 of approval-walk {WALK_NAME}.",
            f"{ANSWER_DISCARDED}, because no message of yours showed item 4 of 9.",
            reason,
            "Record nothing in the walk-minutes and act on none of the answer.",
            "Show the user item 4 of 9 as the walk-document now has it, the text between the BEGIN and END lines "
            f"below, unchanged and not inside a code block, then end your message with {CLOSING_LINE_NAMED}, and "
            "wait for him to type his answer again, because only an answer typed after he has seen that text counts.",
            "BEGIN", *SHOWN_ITEM_TEXT.split("\n"), "END"]


def never_shown_reason(item="item 4 of 9"):
    return ("No message of yours in this agent-session's transcript has a line that, once all its Markdown markup, "
            f"such as `#` marks, a list bullet, `>` or `**`, is taken out, opens with the words of {item}'s heading. "
            "The hook does not read an "
            "earlier agent-session's transcript, so an item shown only before the last session-handoff must be shown "
            "again in this agent-session.")


NEVER_SHOWN_REASON = never_shown_reason()


def counted(lines):
    """Whether the hook counted the answer: it expanded the answer and did not tell the agent to act on none of it."""
    return lines is not None and "Record nothing in the walk-minutes and act on none of the answer." not in lines


def test_an_answer_counts_when_the_last_message_showing_the_item_holds_its_text_however_marked_up():
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    # The agent's message leaves out the tag lines, wraps lines anew, drops the bold and the link's target, and
    # gives the count an `of M` the walk-document has since changed; text before and after the item is its own.
    message = ("The revised item:\n\n### Item 4 of 8: a filter\n\nA filter would hide\nold rows, as the rows page "
               "shows.\n\n#new  Hide rows older than a year.\n\nRecommendation: leave the filter out.\n\n"
               + ITEM_4_CLOSING_LINE)
    for prompt in ("a", "AO", "Aa", "d", "a, and file a task", "a if the tests pass", "4 a", "all a"):
        lines = case.lines(prompt, case.transcript(message))
        check(f"{prompt!r} counts when the item's text was shown with other markup and line breaks", counted(lines)
              or (prompt == "d" and lines is not None and lines[1].startswith("D means disapprove")),
              f"lines {lines!r}")
    lines = case.lines("a", case.transcript(SHOWN_ITEM))
    check("an answer counts when the message shows the tag lines too", counted(lines), f"lines {lines!r}")
    no_blank_line_after_heading = SHOWN_ITEM_TEXT.replace("a filter\n\nA filter", "a filter\nA filter")
    lines = case.lines("a", case.transcript(no_blank_line_after_heading))
    check("an answer counts when the item's first body line follows its heading line with no blank line between",
          no_blank_line_after_heading != SHOWN_ITEM_TEXT and counted(lines), f"lines {lines!r}")


DECISION_ITEM = """## Item 4 of 9: a filter

A filter would hide old rows. For example, a row from 2024 would vanish.

#new Hide rows older than a year.

#new_if_d Show every row.

[advisor] #case_against weak: old rows confuse readers.

The alternative: add the filter.

**Recommendation: leave the filter out.**"""
DECISION_DOCUMENT = "# A walk\n\n" + DECISION_ITEM + """

## Item 5 of 9: the next item

Recommendation: do the next thing.
"""


def test_a_bold_new_text_label_is_read_as_the_label_by_both_hooks():
    hook = load_short_answer_hook_for_test()
    check("a source `#new **The new text:** X` line is shown as \"If you approve, the new text: X\"",
          hook.new_text_as_shown("#new **The new text:** Show every row.")
          == "If you approve, the new text: Show every row.",
          hook.new_text_as_shown("#new **The new text:** Show every row."))
    check("a source `#new_if_d **The new text:** X` line is shown as \"If you disapprove, the new text: X\"",
          hook.new_text_as_shown("#new_if_d **The new text:** Show every row.")
          == "If you disapprove, the new text: Show every row.",
          hook.new_text_as_shown("#new_if_d **The new text:** Show every row."))
    for spelled in ("#new_\u0131f_d Show every row.", "#NEW_\u0130F_D Show every row."):
        check(f"a mark spelled with a dotless or dotted i, {spelled!r}, is no mark: shown as None, not a KeyError",
              hook.new_text_as_shown(spelled) is None, hook.new_text_as_shown(spelled))
    check("a no-break space after `#new` still strips the bold `The new text:` label",
          hook.new_text_as_shown("#new\xa0**The new text:** Show every row.")
          == "If you approve, the new text: Show every row.",
          hook.new_text_as_shown("#new\xa0**The new text:** Show every row."))
    check_program = load_module_by_path(
        "walk_check_program_for_mark_test",
        HOOK_SCRIPT.parent / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py")
    for line in ("#newé Show every row.", "#NEW Show every row.", "#New: Show every row.",
                 "- #new Show every row.", "#new_if_d Show every row.", "#NEW_IF_D Show every row.",
                 "#newer Show every row."):
        hook_reads_a_mark = hook.new_text_as_shown(line) is not None
        check_reads_a_mark = bool(check_program.new_marks(line, [], [(0, 1)], [line]))
        check(f"the hook and the walk check program agree whether {line!r} is a mark",
              hook_reads_a_mark == check_reads_a_mark, f"hook {hook_reads_a_mark}, check {check_reads_a_mark}")
    check("`#newé`, `#NEW`, `#New:` and `#NEW_IF_D` are no mark to the hook",
          all(hook.new_text_as_shown(line) is None
              for line in ("#newé Show every row.", "#NEW Show every row.", "#New: Show every row.",
                           "#NEW_IF_D Show every row.")))
    check("the walk check program reuses the walk finder module it loaded",
          check_program.load_walk_finder() is check_program.load_walk_finder())
    item = DECISION_ITEM.replace("#new_if_d Show every row.", "#new_if_d **The new text:** Show every row.")
    case = Case(next_to_present="item 4 of 9", document="# A walk\n\n" + item + "\n")
    shown = item.replace("#new_if_d **The new text:** Show", "If you disapprove, the new text: Show")
    lines = case.lines("d", case.transcript(f"{shown}\n\n{ITEM_4_CLOSING_LINE}"))
    check("'d' counts with no model call when `#new_if_d **The new text:** Show every row.` was shown as \"If you "
          "disapprove, the new text: Show every row.\"", counted(lines) and not case.model_calls(), f"lines {lines!r}")


def test_the_walk_finder_module_is_executed_once_however_many_headings_are_read():
    hook = load_short_answer_hook_for_test()
    first = hook.load_walk_finder()
    hook.shown_words("Item 5: the next item", hook.shown_text_parser(first))
    check("the hook reuses the walk finder module it loaded", hook.load_walk_finder() is first)


def test_closing_lines_alone_after_the_item_was_shown_do_not_hide_the_message_that_showed_it():
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    no_link_closing_line = f"Item 4 of 9, a filter · {LETTERS_AFTER_LINK}"
    transcript = case.transcript(SHOWN_DOCUMENT, *[f"Done.\n\n{ITEM_4_CLOSING_LINE}"] * 9,
                                 f"Done.\n\n{no_link_closing_line}")
    lines = case.lines("a", transcript)
    check("an answer after ten messages holding only the item's closing line counts by the message that showed the "
          "item in full", counted(lines), f"lines {lines!r}")


def test_a_deferred_item_shown_word_for_word_counts():
    deferred = SHOWN_DOCUMENT.replace(
        "## Item 4 of 9: a filter", "## Item 4 of 9 (deferred: moved to just before the summary item): a filter")
    case = Case(next_to_present="item 4 of 9", document=deferred)
    lines = case.lines("a", case.transcript(deferred, ITEM_4_CLOSING_LINE))
    check("an answer to a deferred item whose heading, deferred note included, was shown word for word counts",
          counted(lines), f"lines {lines!r}")


OLDER_FORM_DOCUMENT = """# A walk

## Item 4 of 9: a filter

### What a filter does

A filter would hide old rows.

[No decision here; type N or next to continue.](https://claude.ai/artifact/x)

### The choice

Recommendation: leave the filter out.

## Item 5 of 9: the next item

Recommendation: do the next thing.
"""


def test_an_older_form_item_counts_once_the_text_handed_back_is_shown():
    case = Case(next_to_present="item 4 of 9", document=OLDER_FORM_DOCUMENT)
    lines = case.lines("a", case.transcript("Here is the plan.", ITEM_4_CLOSING_LINE))
    check("an answer to an older-form item never shown is refused, with its text handed back",
          lines is not None and "BEGIN" in lines and "END" in lines, f"lines {lines!r}")
    handed_back = "\n".join(lines[lines.index("BEGIN") + 1:lines.index("END")])
    check("the handed-back text keeps the sub-step's no-decision line",
          "No decision here; type N or next to continue." in handed_back, handed_back)
    lines = case.lines("a", case.transcript(f"{handed_back}\n\n{ITEM_4_CLOSING_LINE}"))
    check("an answer to an older-form item counts once the agent has shown the text the hook handed back",
          counted(lines), f"lines {lines!r}")


def test_an_answer_to_an_item_revised_after_it_was_shown_counts_with_no_model_call():
    shown_before_the_rewrite = SHOWN_DOCUMENT.replace("leave the filter out", "add the filter").replace(
        "older than a year", "older than a month")
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    lines = case.lines("a", case.transcript(shown_before_the_rewrite))
    check("the hook counts an answer to an item whose recommendation and new text changed after it was shown",
          counted(lines), f"lines {lines!r}")
    check("the hook calls no model", case.model_calls() == [], case.model_calls())


def test_an_answer_to_an_item_no_message_showed_is_not_counted():
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    lines = case.lines("a", case.transcript("Here is the plan.", ITEM_4_CLOSING_LINE))
    check("an answer when no message showed the item's heading is not counted",
          lines == not_shown_lines("a", NEVER_SHOWN_REASON), f"lines {lines!r}")
    subagent = {"type": "assistant", "isSidechain": True, "timestamp": "2026-11-13T19:00:00Z",
                "message": {"role": "assistant", "content": [{"type": "text", "text": SHOWN_DOCUMENT}]}}
    user = {"type": "user", "message": {"role": "user", "content": SHOWN_DOCUMENT}}
    lines = case.lines("a", case.transcript(ITEM_4_CLOSING_LINE, records=[subagent, user]))
    check("a subagent's message or the user's own showing the item does not count as the agent showing it",
          lines == not_shown_lines("a", NEVER_SHOWN_REASON), f"lines {lines!r}")
    for prompt in ("z", "e", "r", "o"):
        lines = case.lines(prompt, case.transcript("Here is the plan."))
        check(f"{prompt!r} is not checked, since it approves nothing", lines is not None
              and counted(lines), f"lines {lines!r}")


def test_a_numbered_answer_is_checked_only_for_the_waiting_items_it_approves_or_disapproves():
    document = SHOWN_DOCUMENT.replace("## Item 5 of 9: the next item", "## Item 5 of 9: the next item\n\nMore.")
    case = Case(next_to_present="items 4 and 5 of 9", document=document)
    transcript = case.transcript(document.split("## Item 5")[0])
    lines = case.lines("4 a 5 z", transcript)
    check("'4 a 5 z' counts when item 4 was shown, though item 5, deferred, never was", counted(lines),
          f"lines {lines!r}")
    lines = case.lines("4 a 5 a", transcript)
    check("'4 a 5 a' is not counted when item 5 was never shown", lines is not None
          and lines[1:3] == [f"{ANSWER_DISCARDED}, because no message of yours showed item 5 of 9.",
                             never_shown_reason("item 5 of 9")],
          f"lines {lines!r}")
    lines = case.lines("all a", transcript)
    check("'all a' is not counted when one waiting item was never shown", lines is not None
          and "showed item 5 of 9" in lines[1] and not counted(lines),
          f"lines {lines!r}")


def test_an_unreadable_transcript_leaves_the_answer_uncounted_and_names_the_path_and_error():
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    # Paths with a space, so each remedy's command must shell-quote them to name one file.
    missing = case.checkout.parent / "no such transcript.jsonl"
    not_utf8 = case.checkout.parent / "not-utf8.jsonl"
    not_utf8.write_bytes(b'{"type": "assistant", "text": "\xff"}\n{"type": "user"}\n')
    unreadable = case.checkout.parent / "unreadable transcript.jsonl"
    unreadable.write_text("{}\n")
    unreadable.chmod(0)
    new_session = "only a new agent-session, which a session-handoff starts, has a transcript the hook can read."
    remedies = (
        (missing, "FileNotFoundError",
         f"no file is at that path; check with `ls -l {shlex.quote(str(missing))}`, and if it is gone, {new_session}"),
        (not_utf8, "UnicodeDecodeError",
         f"a record in the file is not valid UTF-8 or JSON, which this agent-session cannot repair; {new_session}"),
        (unreadable, "PermissionError",
         f"run `ls -ld {shlex.quote(str(unreadable.parent))} {shlex.quote(str(unreadable))}`, then give the one "
         f"that lacks the permission it, with `chmod u+x {shlex.quote(str(unreadable.parent))}` to enter the "
         f"directory or `chmod u+r {shlex.quote(str(unreadable))}` to read the file, then ask the user to type his "
         "answer again."))
    for path, error, remedy in remedies:
        if error == "PermissionError" and os.access(path, os.R_OK):
            continue  # root reads a file whatever its mode, so this case cannot be caused here
        lines = case.lines("a", path)
        if error != "FileNotFoundError":
            # A transcript that exists but cannot be read also hides who wrote the prompt, which is checked first.
            check(f"a transcript that raises {error} discards the answer as from an unknown author, with its remedy",
                  lines is not None and len(lines) == 5
                  and lines[0].startswith(UNKNOWN_AUTHOR_RULE_ID_OPENING + "The hook discarded the prompt `a`")
                  and f"{path}" in lines[0] and lines[4].startswith(f"The error: {error}(")
                  and lines[2] == f"The remedy: {remedy}", f"lines {lines!r}")
            continue
        check(f"a transcript that raises {error} leaves the answer uncounted, naming the path, the error and its "
              "remedy, and does not ask for the item to be shown again",
              lines is not None and len(lines) == 5
              and lines[1].startswith(f"{ANSWER_DISCARDED}: it could not read this agent-session's transcript, "
                                      f"{path}, which it reads to check that a message showed item 4 of 9. "
                                      f"The error: {error}(")
              and lines[2] == f"The remedy: {remedy}"
              and lines[3] == "Record nothing in the walk-minutes and act on none of the answer."
              and lines[4] == ("Tell the user that line, and that no answer can be counted until the hook can read "
                               "the transcript; do not show him the item again for this, because showing it again "
                               "does not make the transcript readable."), f"lines {lines!r}")
    unreadable.chmod(0o600)


def test_a_payload_with_no_transcript_path_leaves_the_answer_uncounted_and_says_so():
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    payload = {"hook_event_name": "UserPromptSubmit", "session_id": "test-session", "cwd": str(case.checkout),
               "prompt": "a"}
    result = case.run(stdin_text=json.dumps(payload))
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if not_blocked(result) else ""
    lines = context.split("\n")
    check("a payload with no transcript_path leaves the answer uncounted and says the payload names none, not "
          "`transcript None`", result.returncode == 0 and len(lines) == 6 and lines.pop(1) == SETTLED_LINE and lines[1] == (
              f"{ANSWER_DISCARDED}: it could not read this agent-session's transcript, which the hook's payload does "
              "not name, having no transcript_path, which it reads to check that a message showed item 4 of 9. "
              "The error: no transcript_path.")
          and lines[2] == ("The remedy: Claude Code named no transcript, which this agent-session cannot change; "
                           "only a new agent-session, which a session-handoff starts, has a transcript the hook can "
                           "read.") and "None" not in context,
          f"exit {result.returncode}, context {context!r}, stderr {result.stderr!r}")


POINTLESS_HEADING_DOCUMENT = """# A walk

## Item 4 of 9

A filter would hide old rows.

Recommendation: leave the filter out.

## Item 5 of 9: the next item

Recommendation: do the next thing.
"""


def test_closing_lines_of_an_item_whose_heading_has_no_point_do_not_hide_the_message_that_showed_it():
    case = Case(next_to_present="item 4 of 9", document=POINTLESS_HEADING_DOCUMENT)
    closing = f"[Item 4 of 9](https://claude.ai/artifact/x) · {LETTERS_AFTER_LINK}"
    lines = case.lines("a", case.transcript(POINTLESS_HEADING_DOCUMENT, f"Done.\n\n{closing}"))
    check("an answer to an item whose heading is only `## Item 4 of 9` counts after a closing-only message, whose "
          "words also open with `Item 4`", counted(lines), f"lines {lines!r}")


def test_a_heading_line_after_a_list_bullet_a_quote_mark_and_bold_markup_counts_as_showing_the_item():
    # NEVER_SHOWN_REASON names these as markup the hook skips before the heading's words.
    case = Case(next_to_present="item 4 of 9")
    shown = ("> - **Item 4 of 9: a filter**\n\nA filter would hide old rows. The strongest case against: old rows "
             "confuse readers.\n\n**Recommendation: leave the filter out.**")
    lines = case.lines("a", case.transcript(shown))
    check("an answer counts when the message showed the heading after `>`, a list bullet and `**`", counted(lines),
          f"lines {lines!r}")


REFERENCE_LINK_HEADING_DOCUMENT = """# A walk

## Item 4 of 9: [the rows page][rows] hides old rows

A filter would hide them.

Recommendation: leave the filter out.

[rows]: https://example.invalid/rows

## Item 5 of 9: the next item

Recommendation: do the next thing.
"""


def test_a_list_line_that_reads_as_a_reference_definition_only_alone_defines_nothing_for_the_message():
    # The reference is in the heading, the only line the hook compares: read with the list line's definition, it
    # would become a link and no longer match the walk-document's heading, where `[edits 4]` is undefined.
    item = DECISION_ITEM.replace("## Item 4 of 9: a filter", "## Item 4 of 9: a filter, [Proposed edits][edits 4]")
    document = DECISION_DOCUMENT.replace(DECISION_ITEM, item)
    case = Case(next_to_present="item 4 of 9", document=document)
    # The list line above the item names the item's number, so the search for the item's heading reads it alone.
    lines = case.lines("a", case.transcript(f"- outer\n  - inner\n[edits 4]: /docs\n\n{item}\n\n{ITEM_4_CLOSING_LINE}"))
    check("an item shown word for word counts when a list line above it would be a reference definition only if "
          "parsed alone", counted(lines), f"lines {lines!r}")


def test_shown_words_reads_the_whole_texts_references_and_adds_none_to_them():
    hook = load_short_answer_hook_for_test()
    parser = hook.load_walk_finder().markdown_parser()
    env = {}
    parser.parse("[r]: /docs\n", env)
    before = dict(env["references"])
    words = hook.shown_words("a [filter][r]", parser, env)
    check("a reference link cut out of the text renders with the whole text's definition", words == "a filter", words)
    hook.shown_words("[edits 4]: /docs", parser, env)
    check("a line that is a definition only when parsed alone adds nothing to the whole text's references",
          env["references"] == before, env["references"])


def test_an_item_whose_heading_holds_a_reference_link_counts_when_shown_word_for_word():
    case = Case(next_to_present="item 4 of 9", document=REFERENCE_LINK_HEADING_DOCUMENT)
    lines = case.lines("a", case.transcript(REFERENCE_LINK_HEADING_DOCUMENT, ITEM_4_CLOSING_LINE))
    check("an answer counts when the item, whose heading holds a reference link defined below it, was shown word "
          "for word", counted(lines), f"lines {lines!r}")


# The link's definition sits at the end of the walk-document, outside item 4's lines.
REFERENCE_DEFINED_ELSEWHERE_DOCUMENT = """# A walk

## Item 4 of 9: [the rows page][rows] hides old rows

A filter would hide them.

Recommendation: leave the filter out.

## Item 5 of 9: the next item

Recommendation: do the next thing.

[rows]: https://example.invalid/rows
"""


def test_an_item_whose_heading_link_is_defined_outside_the_item_counts_when_shown():
    case = Case(next_to_present="item 4 of 9", document=REFERENCE_DEFINED_ELSEWHERE_DOCUMENT)
    lines = case.lines("a", case.transcript(REFERENCE_DEFINED_ELSEWHERE_DOCUMENT, ITEM_4_CLOSING_LINE))
    check("an answer counts when the item's heading link is defined outside the item and the whole document was "
          "shown", counted(lines), f"lines {lines!r}")
    lines = case.lines("a", case.transcript("Here is the plan.", ITEM_4_CLOSING_LINE))
    handed_back = "\n".join(lines[lines.index("BEGIN") + 1:lines.index("END")]) if lines and "BEGIN" in lines else ""
    lines = case.lines("a", case.transcript(f"{handed_back}\n\n{ITEM_4_CLOSING_LINE}"))
    check("an answer counts once the agent has shown the handed-back text, which lacks the link's definition",
          bool(handed_back) and counted(lines), f"handed back {handed_back!r}, lines {lines!r}")


def test_an_item_whose_heading_link_is_a_file_link_defined_outside_the_item_counts_when_shown():
    document = REFERENCE_DEFINED_ELSEWHERE_DOCUMENT.replace("https://example.invalid/rows",
                                                            "file:///Volumes/nedhome/rows.md")
    case = Case(next_to_present="item 4 of 9", document=document)
    lines = case.lines("a", case.transcript(document, ITEM_4_CLOSING_LINE))
    check("an answer counts when the item's heading link is a file: link defined outside the item and the whole "
          "document was shown", counted(lines), f"lines {lines!r}")


RANGE_HEADING_DOCUMENT = """# A walk

## Items 10 to 12 of 20: grouped

Three small renames.

Recommendation: make the three renames.

## Item 13 of 20: the next item

Recommendation: do the next thing.
"""


def test_an_item_under_a_range_heading_counts_when_the_range_was_shown():
    case = Case(next_to_present="item 11 of 20", document=RANGE_HEADING_DOCUMENT)
    closing = f"[Item 11 of 20, grouped](https://claude.ai/artifact/x) · {LETTERS_AFTER_LINK}"
    lines = case.lines("a", case.transcript(RANGE_HEADING_DOCUMENT.split("## Item 13")[0], closing))
    check("an answer to item 11 counts when the range heading `Items 10 to 12 of 20` and its text were shown",
          counted(lines), f"lines {lines!r}")


def test_a_later_message_naming_the_heading_mid_line_does_not_hide_the_message_that_showed_the_item():
    case = Case(next_to_present="item 4 of 9", document=SHOWN_DOCUMENT)
    reminder = "Still waiting on your answer to Item 4 of 9: a filter as shown above."
    lines = case.lines("a", case.transcript(SHOWN_DOCUMENT, reminder))
    check("an answer counts when a later message names the item's heading mid-line, since only a line that opens "
          "with the heading shows the item", counted(lines), f"lines {lines!r}")


def test_the_item_text_handed_over_is_the_walk_finders_shared_text_as_shown():
    finder = load_walk_finder_for_test()
    parser = finder.markdown_parser()
    units = finder.item_unit_spans(SHOWN_DOCUMENT, parser)
    unit = next(unit for unit in units if "4" in unit[0])
    check("the shared text as shown leaves out the tag lines and keeps the heading's `of M`",
          finder.approval_walk_item_text_as_shown_to_user(SHOWN_DOCUMENT, parser, units, unit, "4") == SHOWN_ITEM_TEXT,
          finder.approval_walk_item_text_as_shown_to_user(SHOWN_DOCUMENT, parser, units, unit, "4"))
    withdrawn = SHOWN_DOCUMENT.replace("\n## Item 5", "\n#### Withdrawn version 1 of item 4\n\nOld text.\n\n## Item 5")
    units = finder.item_unit_spans(withdrawn, parser)
    unit = next(unit for unit in units if "4" in unit[0])
    check("the shared text as shown leaves out a Withdrawn version",
          finder.approval_walk_item_text_as_shown_to_user(withdrawn, parser, units, unit, "4") == SHOWN_ITEM_TEXT)


SUB_STEP_50_1 = """### Item 50.1 of 96: the first part

Recommendation: keep the first part."""
TITLE_OPENING_WITH_AN_ITEM_NUMBER_DOCUMENT = f"""# A walk

## Item 50 of 96: a two-part item

The item in two parts.

{SUB_STEP_50_1}

## Item 36's three added texts

Recommendation: approve the three texts.

## Item 51 of 96: the next item

Recommendation: do the next thing.
"""


def test_a_title_that_opens_with_an_item_number_but_no_label_ends_the_sub_step_above_it():
    finder = load_walk_finder_for_test()
    parser = finder.markdown_parser()
    document = TITLE_OPENING_WITH_AN_ITEM_NUMBER_DOCUMENT
    units = finder.item_unit_spans(document, parser)
    unit = next(unit for unit in units if "50.1" in unit[0])
    shown = finder.approval_walk_item_text_as_shown_to_user(document, parser, units, unit, "50.1")
    check("a `## Item 36's ...` heading below sub-step 50.1 is an unnumbered item, not part of 50.1's text",
          shown == SUB_STEP_50_1 and sum(map(finder.approval_walk_unit_is_unnumbered_item, units)) == 1, shown)
    case = Case(next_to_present="item 50.1 of 96", document=document)
    closing = f"[Item 50.1 of 96, the first part](https://claude.ai/artifact/x) · {LETTERS_AFTER_LINK}"
    lines = case.lines("ao", case.transcript(SUB_STEP_50_1, closing))
    check("an answer to sub-step 50.1 counts when only 50.1's own text was shown", counted(lines), f"lines {lines!r}")
    document = document.replace("## Item 36's three added texts", "## Item 36: three added texts")
    units = finder.item_unit_spans(document, parser)
    unit = next(unit for unit in units if "50.1" in unit[0])
    shown = finder.approval_walk_item_text_as_shown_to_user(document, parser, units, unit, "50.1")
    check("a `## Item 36: ...` heading, which groups items and is no item, still ends sub-step 50.1 above it",
          shown == SUB_STEP_50_1 and not any(map(finder.approval_walk_unit_is_unnumbered_item, units)), shown)


def finder_shown_text(document, number):
    finder = load_walk_finder_for_test()
    parser = finder.markdown_parser()
    units = finder.item_unit_spans(document, parser)
    unit = next(unit for unit in units if number in unit[0])
    return finder.approval_walk_item_text_as_shown_to_user(document, parser, units, unit, number), units


def test_a_label_heading_inside_a_shared_heading_keeps_the_shared_heading_items_apart():
    item_2 = "**Item 2 of 3**\n\nRecommendation: do item 2."
    document = ("# A walk\n\n## Items 1 and 2 of 3\n\n**Item 1 of 3**\n\nRecommendation: do item 1.\n\n"
                f"## Item 2: details\n\n{item_2}\n\n## Item 3 of 3: the last\n\nRecommendation: do item 3.\n")
    shown, _ = finder_shown_text(document, "2")
    check("item 2 under a shared `## Items 1 and 2 of 3` heading and a `## Item 2: details` heading is item 2's "
          "text, not item 1's", shown.endswith(item_2) and "do item 1" not in shown, shown)
    check("the `## Item 2: details` heading is in item 2's text", "## Item 2: details" in shown, shown)
    shown, _ = finder_shown_text(document, "1")
    check("item 1's text under the shared heading ends before `## Item 2: details`, the heading that labels item 2",
          shown.endswith("Recommendation: do item 1.") and "Item 2" not in shown, shown)


def test_a_label_heading_in_a_withdrawn_version_opens_no_item():
    document = ("# A walk\n\n## Items 1 and 2 of 3\n\n#### Withdrawn version 1 of item 1\n\n#### Item 1: old\n\n"
                "Recommendation: old.\n\n**Item 1 of 3**\n\nRecommendation: new.\n\n**Item 2 of 3**\n\n"
                "Recommendation: do item 2.\n")
    shown, _ = finder_shown_text(document, "1")
    check("a `#### Item 1: old` heading after a Withdrawn heading that names item 1 is the withdrawn version's own "
          "and opens no item, so item 1's text holds none of the withdrawn version", "old" not in shown, shown)


def test_a_heading_that_ends_a_shared_heading_unit_ends_its_group_too():
    finder = load_walk_finder_for_test()
    parser = finder.markdown_parser()
    item_2 = "**Item 2 of 3**\n\nRecommendation: do item 2."
    document = ("# A walk\n\n# Items 1 and 2 of 3\n\n**Item 1 of 3**\n\nRecommendation: do item 1.\n\n"
                f"# Part B\n\n{item_2}\n\n# Item 3 of 3: the last\n\nRecommendation: do item 3.\n")
    units = finder.item_unit_spans(document, parser)
    own = [unit for unit in units if unit[0] == ["2"]]
    shown = finder.approval_walk_item_text_as_shown_to_user(document, parser, units, own[0], "2") if own else ""
    check("a `**Item 2 of 3**` below `# Part B`, which ends the shared `# Items 1 and 2 of 3` unit, starts a unit of "
          "its own whose text is item 2's", len(own) == 1 and shown == item_2, f"{units!r} {shown!r}")


def test_a_setext_heading_has_its_own_level_not_its_underline_length():
    document = ("# A walk\n\n# Item 1 of 2: the first\n\nA line.\n\nA setext heading in the body\n---\n\n"
                "Recommendation: do item 1.\n\n# Item 2 of 2: the second\n\nRecommendation: do item 2.\n")
    shown, _ = finder_shown_text(document, "1")
    check("a setext `---` heading in the body of a `#` item does not end it", "do item 1" in shown, shown)
    document = ("# A walk\n\nItem 1 of 2: the first\n---\n\nRecommendation: do item 1.\n\n## Part 2\n\n"
                "Not item 1.\n\nItem 2 of 2: the second\n---\n\nRecommendation: do item 2.\n")
    shown, _ = finder_shown_text(document, "1")
    check("a `## Part 2` heading ends an item on a setext `---` heading", "Not item 1" not in shown, shown)


def test_a_grouping_heading_as_high_as_the_item_above_ends_it():
    document = ("# A walk\n\n## Item 4 of 9: the fourth\n\nRecommendation: do item 4.\n\n"
                "## Items 5 to 6: fixes\n\nThese are smaller.\n\n### Item 5 of 9: the fifth\n\n"
                "Recommendation: do item 5.\n")
    shown, units = finder_shown_text(document, "4")
    finder = load_walk_finder_for_test()
    check("a `## Items 5 to 6: fixes` heading ends the `## Item 4 of 9` item above it and is no unnumbered item",
          "fixes" not in shown and "smaller" not in shown
          and not any(map(finder.approval_walk_unit_is_unnumbered_item, units)), shown)


def test_items_headings_with_words_group_and_amendment_headings_stay_in_their_item():
    document = ('# A walk\n\n## Item 2 of 9: the second\n\nRecommendation: do item 2.\n\n'
                '## Items 3 to 5 are smaller; answer each, as in "3 y, 4 y, 5 n"\n\n'
                '**Item 3 of 9**: the third. Recommendation: do item 3.\n')
    _, units = finder_shown_text(document, "2")
    finder = load_walk_finder_for_test()
    check("a `## Items 3 to 5 are smaller; ...` heading groups items and is no unnumbered item",
          not any(map(finder.approval_walk_unit_is_unnumbered_item, units)), units)
    document = ("# A walk\n\n## Item 20 of 30: the twentieth\n\nThe first version.\n\n"
                "## Item 20, amended: the second version\n\nRecommendation: do the amended item 20.\n\n"
                "## Item 21 of 30: the next\n\nRecommendation: do item 21.\n")
    shown, _ = finder_shown_text(document, "20")
    check("a `## Item 20, amended: ...` heading stays in item 20's text",
          "amended" in shown and "do the amended item 20" in shown and "item 21" not in shown, shown)


def load_walk_finder_for_test():
    path = HOOK_SCRIPT.parent / "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py"
    spec = importlib.util.spec_from_file_location("walk_finder_for_short_answer_hook_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_short_answer_hook_for_test():
    spec = importlib.util.spec_from_file_location("short_answer_hook_for_test", HOOK_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_marker_value_naming_no_item_is_reported_for_a_and_d():
    lines = Case(next_to_present="paused until rewritten").lines("a")
    check("a `#next_to_present` value with no running count is quoted and reported before acting on A",
          lines is not None
          and lines[0] == (EXPANDED_RULE_ID_OPENING + f"The user answered \"a\" to the item its minutes' `#next_to_present` line names, "
                           f"`paused until rewritten`, of approval-walk {WALK_NAME}.")
          and any(line.startswith("The hook could not read the recommendation of ") for line in lines),
          f"lines {lines!r}")
    lines = Case(next_to_present="items 6 to 4 of 9").lines("d")
    check("a backwards range is reported before acting on D",
          lines is not None and any("runs backwards" in line and line.startswith("The hook could not read")
                                    for line in lines), f"lines {lines!r}")


def test_payload_that_is_not_json_is_a_fault():
    result = Case().run(stdin_text="not json")
    check("a payload that is not JSON is reported on stderr with exit 1",
          result.returncode == 1 and result.stdout == ""
          and "short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook: the hook failed" in result.stderr,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_a_mention_of_an_item_inside_another_does_not_take_its_recommendation():
    document = ("# A walk\n\n## Item 4 of 9: four\n\nRecommendation: do four.\n\n## Items 5 and 6 of 9: grouped\n\n"
                "**Item 5 of 9**: the label wording.\n\nRecommendation: adopt label text five.\n\n"
                "**Item 6 of 9**: the button wording.\n\nRecommendation: use the same style as Item 5 of 9.\n\n"
                "## Item 7 of 9: seven\n\nRecommendation: do seven.\n")
    lines = Case(next_to_present="item 5 of 9", document=document).lines("a")
    check("item 5's recommendation is its own, though item 6 mentions `Item 5 of 9`",
          lines is not None and lines[1].startswith(
              "A means approve: the user agrees with the recommendation of item 5 of 9 (adopt label text five)."),
          f"lines {lines!r}")


def shared_heading_document(parts):
    return ("# A walk\n\n## Item 4 of 9: four\n\nRecommendation: do four.\n\n## Items 5 and 6 of 9: grouped\n\n"
            + parts + "\n## Item 7 of 9: seven\n\nRecommendation: do seven.\n")


SHARED_HEADING_OPENINGS_READ = {
    "a bold count with no `of M`": ("**Item 5: the path.** Recommendation: fix the path.\n\n"
                                     "**Item 6: the sentence.** Recommendation: drop it.\n"),
    "a list item opening with a bold count with no `of M`": ("- **Item 5, the path.** Recommendation: fix the path.\n"
                                                              "- **Item 6, the sentence.** Recommendation: drop it.\n"),
    "a list item opening with a bold count with `of M`": ("- **Item 5 of 9**: the path.\n  Recommendation: fix the path.\n"
                                                           "- **Item 6 of 9**: the sentence.\n  Recommendation: drop it.\n"),
    "a bold label ending in a period": ("**Item 5.** The path. Recommendation: fix the path.\n\n"
                                        "**Item 6.** The sentence. Recommendation: drop it.\n"),
    "a plain label": ("Item 5: the path. Recommendation: fix the path.\n\n"
                      "Item 6. The sentence. Recommendation: drop it.\n"),
}

# Each is a top-level line inside item 5's part, ahead of its recommendation, that only mentions item 6.
MENTIONS_OF_ANOTHER_ITEM = {
    "a plain sentence about item 6": "Item 6 depends on item 5, so answer 5 first.",
    "a bold sentence about item 6": "**Item 6** depends on item 5, so answer 5 first.",
    "a possessive": "Item 6's sentence stays.",
    "a bold possessive": "**Item 6's** sentence stays.",
    "a bold label that ends before `of` another total": "**Item 6** of 8 said the same.",
    "a longer number of another walk": "Item 60 of the previous approval-walk said the same.",
    "a bold longer number of another walk": "**Item 60** of the previous approval-walk said the same.",
    "a bold longer number with its `of` inside the bold": "**Item 60 of the previous approval-walk** said the same.",
    "an item's part number": "Item 6.2 shows the rewrite.",
    "a bold item's part number": "**Item 6.2** shows the rewrite.",
    "a bold item's part number followed by its words": "**Item 6.2 shows** the rewrite.",
    "a plain number followed by more words": "Item 6 of the plan said the same.",
    "a bold number followed by more words": "**Item 6 of the plan** said the same.",
    "a bold label in a list in a quotation": "> - **Item 6: a quotation.** Recommendation: quoted.",
    "a bold label in a nested list": "- Context.\n  - **Item 6: nested.** Recommendation: nested.",
}
FINDER_MODULE_FILE = (HOOK_SCRIPT.parent
                      / "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py")


def test_no_mention_of_another_item_is_read_as_an_opening_in_any_place_an_opening_is_read():
    specification = importlib.util.spec_from_file_location("item_finder", FINDER_MODULE_FILE)
    finder = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(finder)
    parser = finder.markdown_parser()
    for shape, mention in MENTIONS_OF_ANOTHER_ITEM.items():
        # A one-line mention is tried as each place an opening is read: a top-level paragraph, under each emphasis,
        # and the first line of a top-level list item; a mention that has its own structure is tried as written.
        if "\n" in mention or mention.startswith((">", "-")):
            places = {"as written": mention}
        else:
            places = {"a top-level paragraph": mention, "a top-level list item": f"- {mention}",
                      "a paragraph in `__`": mention.replace("**", "__")}
        for place, text in places.items():
            openings = finder.item_opening_lines(f"Before.\n\n{text}\n\nAfter.\n", parser)
            check(f"{shape}, as {place}, is not read as an opening of item 6",
                  not any("6" in numbers for numbers, _ in openings.values()), f"openings {openings!r}")


def test_a_line_that_only_mentions_another_item_does_not_open_it_under_a_shared_heading():
    for shape, mention in MENTIONS_OF_ANOTHER_ITEM.items():
        parts = (f"**Item 5: the path.**\n\n{mention}\n\nRecommendation: fix the path.\n\n"
                 "**Item 6: the sentence.**\n\nRecommendation: drop it.\n")
        for number, recommendation in (("5", "fix the path"), ("6", "drop it")):
            lines = Case(next_to_present=f"item {number} of 9", document=shared_heading_document(parts)).lines("a")
            check(f"under a shared heading, {shape} inside item 5's part does not open item 6, so item {number} reads "
                  "its own recommendation",
                  lines is not None and lines[1].startswith(
                      f"A means approve: the user agrees with the recommendation of item {number} of 9 ({recommendation}).")
                  and not any(line.startswith("The hook could not read") for line in lines), f"lines {lines!r}")


def test_each_item_under_a_shared_heading_reads_its_own_recommendation_from_each_opening_shape():
    for shape, parts in SHARED_HEADING_OPENINGS_READ.items():
        for number, recommendation in (("5", "fix the path"), ("6", "drop it")):
            lines = Case(next_to_present=f"item {number} of 9", document=shared_heading_document(parts)).lines("a")
            check(f"under a shared heading, item {number} opening with {shape} reads its own recommendation",
                  lines is not None and lines[1].startswith(
                      f"A means approve: the user agrees with the recommendation of item {number} of 9 ({recommendation}).")
                  and not any(line.startswith("The hook could not read") for line in lines), f"lines {lines!r}")


SHARED_HEADING_OPENINGS_NOT_READ = {
    "a continuation line": ("**Item 5 of 9**: the path.\nRecommendation: fix the path.\n"
                            "**Item 6 of 9**: the sentence.\nRecommendation: drop it.\n", "item 6"),
    "a line inside <details>": ("**Item 5 of 9**: the path.\nRecommendation: fix the path.\n\n<details>\n"
                                "**Item 6 of 9**: the sentence.\nRecommendation: drop it.\n</details>\n", "item 6"),
    "a plain list item": ("- Item 5: the path. Recommendation: fix the path.\n"
                          "- Item 6: the sentence. Recommendation: drop it.\n", "item 5, item 6"),
    "a plain list item with the full count": ("- Item 5 of 9: the path. Recommendation: fix the path.\n"
                                              "- Item 6 of 9: the sentence. Recommendation: drop it.\n",
                                              "item 5, item 6"),
    "a bold number with no `Item`": ("**5. The path.** Recommendation: fix the path.\n\n"
                                     "**6. The sentence.** Recommendation: drop it.\n", "item 5, item 6"),
    "a count of another document's items": ("Item 5 of the plan: the path. Recommendation: fix the path.\n\n"
                                            "Item 6 of the plan: the sentence. Recommendation: drop it.\n",
                                            "item 5, item 6"),
}


def test_items_under_a_shared_heading_whose_openings_are_not_read_get_no_recommendation_and_the_reason():
    for shape, (parts, missing) in SHARED_HEADING_OPENINGS_NOT_READ.items():
        for number in ("5", "6"):
            lines = Case(next_to_present=f"item {number} of 9", document=shared_heading_document(parts)).lines("a")
            check(f"under a shared heading with more than one recommendation, item {number}, where an item opens with "
                  f"{shape}, gets no recommendation and the line saying why",
                  lines is not None
                  and lines[1] == f"A means approve: the user agrees with the recommendation of item {number} of 9. "
                                  "Do what the recommendation says."
                  and any(line.startswith(f"The hook could not read the recommendation of item {number} of 9: it is "
                                          "one of the items under the walk-document's heading `## Items 5 and 6 of 9: "
                                          "grouped`")
                          and f"because {missing} has no opening it reads" in line for line in lines),
                  f"lines {lines!r}")


def test_items_under_a_shared_heading_with_no_openings_and_no_recommendation_line_say_there_is_none():
    document = shared_heading_document("Item five fixes a path. Item six drops a sentence.\n")
    for number in ("5", "6"):
        lines = Case(next_to_present=f"item {number} of 9", document=document).lines("a")
        check(f"under a shared heading with no openings and no recommendation, item {number} gets the line saying "
              "it has no recommendation line, not that its part could not be told apart",
              lines is not None and unknown_line(f"item {number} of 9", NO_RECOMMENDATION, "A") in lines
              and not any("has no opening it reads" in line for line in lines), f"lines {lines!r}")


def test_bump_on_an_open_walk_runs_check_bump_with_the_title_and_without_a_walk_prints_nothing():
    case = Case(next_to_present="item 4 of 9")
    result = case.run("Bump the code proposals ", process_cwd=Case().checkout)
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout else ""
    check("bump and a title, with the hook process started in another checkout, find the approval-walk by the "
          "payload's cwd and tell the agent to run check --bump with that title and the reply as typed",
          result.returncode == 0
          and f"before item 4 of 9 of approval-walk {WALK_NAME}" in context
          and "check --bump 'the code proposals' --user-reply-as-typed 'Bump the code proposals'" in context
          and str(HOOK_SCRIPT.parent / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py")
          in context,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = Case().run("bump the code proposals")
    check("bump with no approval-walk open prints nothing",
          result.returncode == 0 and result.stdout == "" and result.stderr == "",
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = case.run("bump")
    check("bump with no title is not a bump, so it is a reply in the user's own words",
          is_only_the_own_words_message(result), f"exit {result.returncode}, stdout {result.stdout!r}")
    result = Case().run("bump")
    check("bump with no title and no approval-walk prints nothing",
          result.returncode == 0 and result.stdout == "", f"exit {result.returncode}, stdout {result.stdout!r}")


OWN_WORDS_RULE_OPENING = "[rule walk-me-through-hook-instruction-to-agent-rewrite-approval-walk-item-when-discussion-found-better-way] "
APPROVED_SENTENCE = (
    "When the discussion of an item finds a better way than its recommendation, whether its alternative or an "
    "idea the item does not name, rewrite the item's recommendation as that way, its alternative as the old "
    "recommendation and its heading as what A does under the new recommendation, update its `#case_against` to "
    "the strongest case against the new recommendation, and its `#new` and `#new_if_d` lines so that `#new` holds "
    "what A adds and `#new_if_d` what D adds, show the revised item, and record only an answer given to the "
    "revised item.")


def context_lines(result):
    return OutputLines(without_copy_failed_lines(
        json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"].split("\n")) if result.stdout else [])


def test_settled_line_holds_the_sentence_the_skill_holds_word_for_word():
    check("the hook's line is the condition, then the approved sentence",
          SETTLED_LINE == ("Act on this line only if the discussion of the waiting approval-walk item found a better "
                           "way than its recommendation: " + APPROVED_SENTENCE), SETTLED_LINE)
    check("the skill's section Advancing holds the approved sentence, right after its sentence on answers in the "
          "user's own words",
          "ask as the list below says for an unclear reply. " + APPROVED_SENTENCE + " An answer that makes a change"
          in SKILL_FILE.read_text())


def test_settled_line_shown_for_a_reply_in_own_words_and_for_a_ao_aa_and_approved():
    for prompt in ("I think we should take the other option", "a", "AO", "Aa", "approved", "approve as obvious",
                   "A, but keep it short", "all a", "4 a"):
        result = Case(next_to_present="item 4 of 9").run(prompt)
        check(f"{prompt!r} while an item waits shows the settled line, exit 0",
              result.returncode == 0 and SETTLED_LINE in context_lines(result),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_settled_line_comes_right_after_the_opening_and_keeps_the_short_answers_lines():
    result = Case(next_to_present="item 4 of 9").run("a")
    lines = context_lines(result)
    check("A's opening, then the settled line, then its meaning lines and the reply line",
          len(lines) == 5 and lines[0].startswith(EXPANDED_RULE_ID_OPENING) and lines[1] == SETTLED_LINE
          and lines[2].startswith("A means approve") and lines[4] == USER_REPLY_LINE.format(reply="a"),
          f"lines {lines!r}")


def test_settled_line_not_shown_for_other_answers_or_with_no_item_waiting():
    for prompt in ("d", "z", "r", "e", "o", "m", "o2", "disapproved", "defer", "4 d"):
        result = Case(next_to_present="item 4 of 9").run(prompt)
        check(f"{prompt!r} does not show the settled line", SETTLED_LINE not in context_lines(result),
              f"stdout {result.stdout!r}")
    for prompt in ("I think we should take the other option", "next"):
        result = Case().run(prompt)
        check(f"{prompt!r} with no approval-walk prints nothing",
              result.returncode == 0 and result.stdout == "" and result.stderr == "", f"stdout {result.stdout!r}")
        closed = Case(next_to_present="none, closed")
        result = closed.run(prompt)
        check(f"{prompt!r} with only a closed approval-walk prints nothing",
              result.returncode == 0 and result.stdout == "" and result.stderr == "", f"stdout {result.stdout!r}")
    for prompt in ("a", "approved"):
        check(f"{prompt!r} with no approval-walk does not show the settled line",
              SETTLED_LINE not in context_lines(Case().run(prompt)))


def test_settled_line_not_shown_for_a_prompt_the_user_did_not_type():
    case = Case(next_to_present="item 4 of 9")
    for prompt in ("<task-notification>a task ended</task-notification>",
                   "<cross-session-message from=\"x\">hello</cross-session-message>"):
        result = case.run(prompt)
        check(f"{prompt[:24]!r} prints nothing", result.returncode == 0 and result.stdout == "",
              f"stdout {result.stdout!r}")
    result = case.run("take the other option", environment={"CLAUDE_CODE_SESSION_ATTENDED": "0"})
    check("a reply in a headless agent-session prints nothing", result.returncode == 0 and result.stdout == "",
          f"stdout {result.stdout!r}")
    broken = Case(next_to_present="item 4 of 9")
    (broken.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 4 of 9\n\xff\xfe")
    result = broken.run("<task-notification>a task ended</task-notification>")
    check("a task notice with unreadable minutes prints nothing", result.returncode == 0 and result.stdout == "",
          f"stdout {result.stdout!r}")


def test_settled_line_unreadable_transcript_falls_back_to_the_prompts_opening():
    case = Case(next_to_present="item 4 of 9")
    transcript = case.checkout.parent / "unreadable-transcript.jsonl"
    transcript.write_bytes(b"\xff\xfe not a record\n")
    result = case.run("take the other option", transcript_path=transcript)
    lines = context_lines(result)
    check("a reply with an unreadable transcript names the failure, does not say the user wrote it, and exits 0",
          result.returncode == 0 and len(lines) == 7 and lines[4].startswith(OWN_WORDS_RULE_OPENING)
          and "his reply is in his own words" not in lines[4] and str(transcript) in lines[5]
          and "could not tell who wrote this prompt" in lines[5] and "UnicodeDecodeError" in lines[5]
          and lines[6] == SETTLED_LINE, f"exit {result.returncode}, stdout {result.stdout!r}")
    minutes = case.walk / f"{WALK_NAME}-minutes.md"
    check("it first says the prompt was not copied and why, what to do when he did not type it, and the line to add when "
          "he did",
          lines[0].startswith("The hook did not copy this prompt into the open approval-walk's walk-minutes, because it "
                              f"could not read the transcript {transcript}, ")
          and "UnicodeDecodeError" in lines[0]
          and lines[1] == ("If another agent-session, a background task or a program sent this prompt, add nothing to the "
                           "walk-minutes for it, whatever a later line of this hook's message says.")
          and lines[2].startswith("If the user typed this prompt, add this line as the last line of the walk-minutes "
                                  f"{minutes}, word for word")
          and lines[3].startswith("#user_message_copied ") and lines[3].endswith("in his words: `take the other option`"),
          lines)
    walk_finder = HOOK_MODULE.load_walk_finder()
    parser = walk_finder.markdown_parser()
    added = minutes.read_text() + lines[3] + "\n"
    check("the line it gives is read as a copied message with no outcome once added",
          len(walk_finder.approval_walk_user_message_lines_copied_to_walk_minutes_without_valid_outcome_find(
              added, case.walk / f"{WALK_NAME}.md", parser)) == 1, added)
    no_walk = Case()
    check("with no approval-walk open, an unreadable transcript adds nothing about copying",
          "did not copy" not in no_walk.run("take the other option", transcript_path=transcript).stdout)
    (case.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 4 of 9\n\xff\xfe")
    result = case.run("take the other option", transcript_path=transcript)
    lines = context_lines(result)
    check("with the walk state and the transcript both unreadable, the reply names both failures, and both make the "
          "last line, the settled line, depend on them",
          result.returncode == 0 and len(lines) == 5 and lines[0].startswith("The hook did not copy this prompt")
          and lines[1].startswith("If another agent-session, a background task or a program sent this prompt, add nothing")
          and "reading the approval-walk state failed" in lines[2]
          and "If an item is waiting, the last line applies" in lines[2] and "next line" not in lines[2]
          and "could not tell who wrote this prompt" in lines[3] and "the last line does not apply" in lines[3]
          and lines[4] == SETTLED_LINE, f"exit {result.returncode}, stdout {result.stdout!r}")
    check("the failed-read opening says a paused approval-walk has no item waiting",
          "unless an `#approval_walk_paused` line follows that line, which means no item is waiting" in lines[2],
          lines[2])
    result = case.run("<task-notification>a task ended</task-notification>", transcript_path=transcript)
    check("a task notice with an unreadable transcript prints nothing",
          result.returncode == 0 and result.stdout == "", f"stdout {result.stdout!r}")


def transcript_ending_with_prompt_record(case, prompt, turn_origin, prompt_source):
    """The case's transcript, the walk-document shown in full, then the prompt's own record as Claude Code writes it."""
    document = case.walk / f"{WALK_NAME}.md"
    transcript = case.transcript(document.read_text() if document.is_file() else "")
    with open(transcript, "a", encoding="utf-8") as records:
        records.write(json.dumps({"type": "user", "turnOrigin": turn_origin, "promptSource": prompt_source,
                                  "origin": {"kind": turn_origin},
                                  "message": {"role": "user", "content": prompt}}) + "\n")
    return transcript


def test_a_short_answer_or_bump_the_user_did_not_type_prints_nothing():
    cases = {"an open walk": Case(next_to_present="item 4 of 9"), "no open walk": Case()}
    unreadable = Case(next_to_present="item 4 of 9")
    (unreadable.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 4 of 9\n\xff\xfe")
    cases["unreadable minutes"] = unreadable
    for where, case in cases.items():
        for prompt in ("a", "approve item 4", "r", "bump the code proposals"):
            for origin, source in (("peer", "system"), ("task_notification", "system"), ("sdk", "sdk"),
                                   ("scheduled", "system")):
                result = case.run(prompt, transcript_path=transcript_ending_with_prompt_record(case, prompt, origin,
                                                                                                source))
                check(f"{prompt!r} with {where}, whose transcript record has turnOrigin {origin}, prints nothing",
                      result.returncode == 0 and result.stdout == "" and result.stderr == "",
                      f"exit {result.returncode}, stdout {result.stdout!r}")
            result = case.run(prompt, environment={"CLAUDE_CODE_SESSION_ATTENDED": "0"})
            check(f"{prompt!r} with {where} in a headless agent-session prints nothing",
                  result.returncode == 0 and result.stdout == "", f"stdout {result.stdout!r}")


def test_a_short_answer_the_user_typed_or_queued_is_expanded_as_his():
    case = Case(next_to_present="item 4 of 9")
    for source in ("typed", "queued"):
        lines = case.lines("a", transcript_path=transcript_ending_with_prompt_record(case, "a", "human", source))
        check(f"an A whose transcript record has turnOrigin human and promptSource {source} is the user's answer",
              lines is not None and lines[0] == EXPANDED_RULE_ID_OPENING
              + f"The user answered \"a\" to item 4 of 9 of approval-walk {WALK_NAME}."
              and lines[1].startswith("A means approve"), lines)
    lines = case.lines("a")
    check("an A with no record of its own yet in the transcript, as on a session's first prompt, is the user's answer",
          lines is not None and lines[0].startswith(EXPANDED_RULE_ID_OPENING + "The user answered \"a\""), lines)


def test_a_short_answer_or_bump_with_an_unreadable_transcript_is_discarded_and_not_called_the_users():
    for case in (Case(next_to_present="item 4 of 9"), Case()):
        transcript = case.checkout.parent / "unreadable-transcript.jsonl"
        transcript.write_bytes(b"\xff\xfe not a record\n")
        for prompt in ("a", "bump the code proposals"):
            result = case.run(prompt, transcript_path=transcript)
            lines = context_lines(result)
            check(f"{prompt!r} with an unreadable transcript is discarded with the error and its remedy, exit 0",
                  result.returncode == 0 and len(lines) == 5
                  and lines[0].startswith(UNKNOWN_AUTHOR_RULE_ID_OPENING + f"The hook discarded the prompt `{prompt}`")
                  and str(transcript) in lines[0]
                  and lines[1] == ("Record nothing in the walk-minutes, and act on none of the prompt as an answer: an "
                               "approval-walk item waiting for the user's answer stays waiting.")
                  and lines[2].startswith("The remedy: a record in the file is not valid UTF-8 or JSON")
                  and lines[3].startswith("Carry out the remedy if this agent-session can.")
                  and lines[4].startswith("The error: UnicodeDecodeError")
                  and "The user answered" not in result.stdout and "means approve" not in result.stdout,
                  f"exit {result.returncode}, stdout {result.stdout!r}")


def test_a_short_answer_is_matched_to_its_own_record_by_prompt_id_when_the_payload_and_the_record_carry_one():
    case = Case(next_to_present="item 4 of 9")

    def transcript_ending_with(turn_origin, prompt_id):
        transcript = transcript_ending_with_prompt_record(case, "a", turn_origin, "system")
        records = [json.loads(line) for line in transcript.read_text().splitlines()]
        if prompt_id:
            records[-1]["promptId"] = prompt_id
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))
        return transcript
    result = case.run("a", transcript_path=transcript_ending_with("scheduled", "previous-prompt"),
                      prompt_id="current-prompt")
    check("an A whose payload prompt_id differs from the promptId of the newest record, a scheduled A of the same "
          "text, is not taken for that record and is expanded as the user's answer",
          context_lines(result)[0].startswith(EXPANDED_RULE_ID_OPENING + "The user answered \"a\""),
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = case.run("a", transcript_path=transcript_ending_with("scheduled", "current-prompt"),
                      prompt_id="current-prompt")
    check("an A whose own record, found by prompt id, is a scheduled task's prints nothing",
          result.returncode == 0 and result.stdout == "", f"stdout {result.stdout!r}")
    result = case.run("a", transcript_path=transcript_ending_with("human", "current-prompt"),
                      prompt_id="current-prompt")
    check("an A whose own record, found by prompt id, says the user typed it is expanded as his answer",
          context_lines(result)[0].startswith(EXPANDED_RULE_ID_OPENING + "The user answered \"a\""),
          f"stdout {result.stdout!r}")
    for record_id, payload_id in ((None, "current-prompt"), ("current-prompt", None)):
        result = case.run("a", transcript_path=transcript_ending_with("scheduled", record_id), prompt_id=payload_id)
        check(f"with a prompt id on only the {'payload' if payload_id else 'record'}, an A is matched to the newest "
              "record by its text, a scheduled A, and prints nothing",
              result.returncode == 0 and result.stdout == "", f"stdout {result.stdout!r}")


def test_a_large_undecodable_record_leaves_the_discard_instructions_where_the_agent_sees_them():
    case = Case(next_to_present="item 4 of 9")
    transcript = case.checkout.parent / "large-undecodable.jsonl"
    transcript.write_bytes(b'{"type": "user", "text": "' + b"x" * 15500 + b'\xff"}\n')
    result = case.run("a", transcript_path=transcript)
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout else ""
    check("with a 15.5 KB undecodable record, the discard's do-nothing line comes within the first 2,000 characters "
          "and the error, last, is cut to 300 characters",
          result.returncode == 0
          and 0 <= context.find("Record nothing in the walk-minutes") < 2000
          and context.splitlines()[-1].startswith("The error: UnicodeDecodeError")
          and len(context.splitlines()[-1]) == len("The error: ") + 300 + len("….")
          and len(context) < 2000,
          f"exit {result.returncode}, context length {len(context)}, start {context[:300]!r}")


def test_the_prompts_author_is_read_once_for_each_prompt():
    case = Case(next_to_present="item 4 of 9")
    transcript = case.transcript((case.walk / f"{WALK_NAME}.md").read_text())
    hook = load_module_by_path("short_answer_hook_author_read_counted", HOOK_SCRIPT)
    hook.agent_session_unattended = lambda: False
    reads = []
    read = hook.prompt_typed_by_user_and_transcript_read_error

    def counted_read(payload):
        reads.append(payload["prompt"])
        return read(payload)
    hook.prompt_typed_by_user_and_transcript_read_error = counted_read
    for prompt in ("99 r", "take the other option", "a"):
        reads.clear()
        output = hook.output_for({"prompt": prompt, "cwd": str(case.checkout), "transcript_path": str(transcript)})
        check(f"{prompt!r} reads its author once, for the copy into the walk-minutes and its own output both",
              output is not None and reads == [prompt], f"reads {reads!r}, output {output!r}")
    reads.clear()
    failures_left = [RuntimeError("author read broke")]

    def read_fails_once(payload):
        reads.append(payload["prompt"])
        if failures_left:
            raise failures_left.pop()
        return read(payload)
    hook.prompt_typed_by_user_and_transcript_read_error = read_fails_once
    output = hook.output_for({"prompt": "take the other option", "cwd": str(case.checkout),
                              "transcript_path": str(transcript)})
    context = output["hookSpecificOutput"]["additionalContext"] if output else ""
    check("an author read that raises is not kept: the copy reports it and the reply's own output reads again",
          reads == ["take the other option"] * 2 and "author read broke" in context and SETTLED_LINE in context,
          f"reads {reads!r}, context {context!r}")


def test_settled_line_shown_for_a_numbered_answer_that_approves_only_some_parts():
    case = Case(next_to_present="item 4 of 9", document=PARTS_DOCUMENT)
    for prompt in ("1 a 2 d", "1 d 2 a 3 d"):
        result = case.run(prompt)
        check(f"{prompt!r}, which approves one part and disapproves another, shows the settled line",
              result.returncode == 0 and SETTLED_LINE in context_lines(result),
              f"exit {result.returncode}, stdout {result.stdout!r}")
    result = case.run("1 d 2 d 3 d")
    check("'1 d 2 d 3 d', which approves no part, has no settled line", SETTLED_LINE not in context_lines(result),
          result.stdout)


def test_settled_line_a_transcript_record_whose_message_is_a_string_counts_as_a_failed_read():
    case = Case(next_to_present="item 4 of 9")
    document = (case.walk / f"{WALK_NAME}.md").read_text()
    transcript = case.transcript(document)
    with open(transcript, "a", encoding="utf-8") as records:
        records.write(json.dumps({"type": "user", "turnOrigin": "user", "message": "a"}) + "\n")
    result = case.run("a", transcript_path=transcript)
    lines = context_lines(result)
    check("an A whose newest turnOrigin record has a string message is discarded with the AttributeError and its "
          "remedy, and exits 0",
          result.returncode == 0 and len(lines) == 5
          and lines[0].startswith(UNKNOWN_AUTHOR_RULE_ID_OPENING + "The hook discarded the prompt `a`")
          and lines[4].startswith("The error: AttributeError")
          and lines[2].startswith("The remedy: record_text in ") and "cannot read a record in the file" in lines[2]
          and "means approve" not in result.stdout,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = case.run("take the other option", transcript_path=transcript)
    lines = context_lines(result)
    check("a reply in his own words with that record names the failed transcript read and exits 0",
          result.returncode == 0 and len(lines) == 7 and "could not tell who wrote this prompt" in lines[5]
          and "AttributeError" in lines[5] and lines[6] == SETTLED_LINE,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_a_task_notice_whose_newest_record_has_a_null_text_block_is_not_copied_as_his_words():
    case = Case(next_to_present="item 4 of 9")
    transcript = case.transcript((case.walk / f"{WALK_NAME}.md").read_text())
    with open(transcript, "a", encoding="utf-8") as records:
        records.write(json.dumps({"type": "user", "turnOrigin": "task-notification",
                                  "message": {"role": "user", "content": [{"type": "text", "text": None}]}}) + "\n")
    minutes = (case.walk / f"{WALK_NAME}-minutes.md").read_text()
    result = case.run("<task-notification>a task ended</task-notification>", transcript_path=transcript)
    check("a task notice whose newest record holds a null text block prints nothing and copies nothing",
          result.returncode == 0 and result.stdout == "" and (case.walk / f"{WALK_NAME}-minutes.md").read_text() == minutes,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_a_failure_before_the_prompts_author_is_known_gives_no_copy_instructions():
    case = Case(next_to_present="item 4 of 9")
    saved = HOOK_MODULE.prompt_typed_by_user_and_transcript_read_error, HOOK_MODULE.agent_session_unattended

    def author_read_fails(payload):
        raise RuntimeError("author read broke")
    HOOK_MODULE.prompt_typed_by_user_and_transcript_read_error = author_read_fails
    HOOK_MODULE.agent_session_unattended = lambda: False
    try:
        lines = HOOK_MODULE.user_message_copied_to_walk_minutes({"prompt": "take the other option",
                                                                 "cwd": str(case.checkout)})
    finally:
        HOOK_MODULE.prompt_typed_by_user_and_transcript_read_error, HOOK_MODULE.agent_session_unattended = saved
    check("a failure before the prompt's author is known says so and tells the agent to add nothing",
          len(lines) == 1 and "failed while finding out whether the user typed it" in lines[0]
          and "author read broke" in lines[0] and "Add nothing to the walk-minutes" in lines[0], repr(lines))


def test_settled_line_a_newest_turn_origin_record_with_no_message_is_no_match_not_a_failed_read():
    case = Case(next_to_present="item 4 of 9")
    document = (case.walk / f"{WALK_NAME}.md").read_text()
    transcript = case.transcript(document)
    with open(transcript, "a", encoding="utf-8") as records:
        records.write(json.dumps({"type": "system", "subtype": "turn_duration", "turnOrigin": "peer"}) + "\n")
    result = case.run("a", transcript_path=transcript)
    check("an A whose newest turnOrigin record is a turn_duration record with no message is read by its opening "
          "as the user's: exits 0 and shows the settled line",
          result.returncode == 0 and SETTLED_LINE in context_lines(result),
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = case.run("take the other option", transcript_path=transcript)
    check("a reply in his own words with that record gives no failed-transcript-read line and exits 0",
          result.returncode == 0 and context_lines(result)
          and not any("could not tell who wrote this prompt" in line for line in context_lines(result)),
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


def test_own_words_output_given_the_walk_state_already_read_does_not_read_it_again():
    import types
    hook = load_module_by_path("short_answer_hook_under_test", HOOK_SCRIPT)
    hook.agent_session_unattended = lambda: False

    def read_again():
        raise AssertionError("the approval-walk state was read a second time")
    hook.load_walk_finder = read_again
    payload = {"prompt": "repeat 99", "cwd": "/nonexistent"}
    walk = types.SimpleNamespace(item="item 4 of 9", name=WALK_NAME, numbers=["4"], minutes=None)
    try:
        output = hook.own_words_output(payload, walk)
        context = output["hookSpecificOutput"]["additionalContext"].split("\n")
    except Exception as error:
        context = [repr(error)]
    check("given read_walk's result, own_words_output names its item and does not read the walk again",
          context[0].endswith(f"item 4 of 9 of approval-walk {WALK_NAME} is waiting for the user's answer, and his "
                              "reply is in his own words.") and context[-1] == SETTLED_LINE, f"context {context!r}")
    output = hook.own_words_output(payload, None)
    check("given read_walk's result of no open walk, own_words_output prints nothing", output is None, repr(output))


def test_settled_line_follows_every_line_of_an_answer_typed_on_several_lines():
    case = Case(next_to_present="item 4 of 9")
    context = "\n".join(context_lines(case.run("a, keep it short\nand also rename it")))
    check("the settled line is not inside the user's quoted answer",
          SETTLED_LINE in context and "and also rename it" in context
          and context.index("and also rename it") < context.index(SETTLED_LINE), context)


def test_settled_line_failure_reading_the_walk_keeps_short_answer_output_and_reports_on_own_words():
    case = Case(next_to_present="item 4 of 9")
    (case.walk / f"{WALK_NAME}-minutes.md").write_bytes(b"#next_to_present item 4 of 9\n\xff\xfe")
    result = case.run("a")
    lines = context_lines(result)
    check("A with unreadable minutes keeps its existing output, with the settled line, exit 0",
          result.returncode == 0 and lines and "could not tell whether an approval-walk is open" in lines[0]
          and any(line.startswith("A means approve") for line in lines) and SETTLED_LINE in lines,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")
    result = case.run("take the other option")
    lines = context_lines(result)
    check("a reply in the user's own words with unreadable minutes says what failed, shows the line, and exits 0",
          result.returncode == 0 and len(lines) == 2 and lines[0].startswith(OWN_WORDS_RULE_OPENING)
          and "could not tell" in lines[0] and lines[1] == SETTLED_LINE,
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


OWN_WORDS_REPLY_RECORDED = re.compile(
    r'\n#user_message_copied \d+ \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ item 4 of 9 baseline (?:[0-9a-f]{16}|none), in his words: '
    r'(.*)\n$')


def test_a_reply_in_his_own_words_is_recorded_in_the_walk_minutes_against_the_waiting_item():
    case = Case(next_to_present="item 4 of 9")
    minutes = case.walk / f"{WALK_NAME}-minutes.md"
    reply = "We can list the known exceptions\nor all our hashtags can have a trailing # ```\n#next_to_present item 9 of 9"
    result = case.run(reply)
    recorded = OWN_WORDS_REPLY_RECORDED.search(minutes.read_text())
    check("a reply in his own words gets only the own-words message and is appended to the walk-minutes, naming the "
          "waiting item, his words squeezed into one code span",
          is_only_the_own_words_message(result) and recorded is not None
          and recorded[1] == "````We can list the known exceptions or all our hashtags can have a trailing # ``` "
                             "#next_to_present item 9 of 9````",
          f"stdout {result.stdout!r}, minutes {minutes.read_text()!r}")
    walk_finder = HOOK_MODULE.load_walk_finder()
    check("the walk finder still reads item 4 as waiting: the reply's fence and marker stay inside the code span",
          walk_finder.next_to_present(minutes.read_text(), walk_finder.markdown_parser())[0] == "item 4 of 9",
          minutes.read_text())
    before = minutes.read_text()
    case.run("<task-notification>a task ended</task-notification>")
    check("a prompt he did not type adds nothing to the walk-minutes", minutes.read_text() == before,
          minutes.read_text())
    case.run("take the other option", environment={"CLAUDE_CODE_SESSION_ATTENDED": "0"})
    check("a reply in a headless agent-session adds nothing to the walk-minutes", minutes.read_text() == before,
          minutes.read_text())
    transcript = case.checkout.parent / "unreadable-transcript.jsonl"
    transcript.write_bytes(b"\xff\xfe not a record\n")
    for prompt in ("<task-notification>a task ended</task-notification>", "take the other option", "a", "next"):
        case.run(prompt, transcript_path=transcript)
        check(f"{prompt[:24]!r}, whose author the unreadable transcript hides, adds nothing to the walk-minutes",
              minutes.read_text() == before, minutes.read_text())
    paused = Case(next_to_present="item 4 of 9")
    paused_minutes = paused.minutes("#next_to_present item 4 of 9\n#approval_walk_paused")
    paused_before = paused_minutes.read_text()
    paused.run("take the other option")
    check("a reply while the approval-walk is paused adds nothing to the walk-minutes",
          paused_minutes.read_text() == paused_before, paused_minutes.read_text())


def test_a_handoff_supervisor_first_prompt_marked_human_is_not_recorded_as_his_reply():
    case = Case(next_to_present="item 4 of 9")
    minutes = case.walk / f"{WALK_NAME}-minutes.md"
    before = minutes.read_text()
    prompt = ("Read /home/nedlern/.claude/handoffs/ned-box-helper-dialog-0058.md — the dialog from the session you are "
              "continuing, written at 2026-11-25T20:32:08Z. Then take the next step.")
    document = (case.walk / f"{WALK_NAME}.md").read_text()
    transcript = case.transcript(document, records=[
        {"type": "user", "turnOrigin": "human", "origin": {"kind": "human"},
         "message": {"role": "user", "content": prompt}}])
    lines = [line for line in transcript.read_text().splitlines()]
    transcript.write_text("\n".join(lines[1:] + lines[:1]) + "\n")
    result = case.run(prompt, transcript_path=transcript)
    check("the handoff-supervisor's first prompt, which Claude Code marks human, gets no own-words message and adds "
          "nothing to the walk-minutes",
          result.returncode == 0 and not result.stdout.strip() and minutes.read_text() == before,
          f"exit {result.returncode}, stdout {result.stdout!r}, minutes {minutes.read_text()!r}")


def test_a_recorded_reply_is_a_paragraph_of_its_own_so_an_html_comment_above_cannot_swallow_its_code_span():
    case = Case(next_to_present="item 4 of 9")
    minutes = case.minutes("item 3 of 9: answer A <!-- note -->\n#next_to_present item 4 of 9")
    case.run("#next_to_present closed <!--")
    walk_finder = HOOK_MODULE.load_walk_finder()
    check("a reply holding `<!--` after minutes whose last paragraph holds an inline HTML comment leaves item 4 "
          "waiting",
          walk_finder.next_to_present(minutes.read_text(), walk_finder.markdown_parser())[0] == "item 4 of 9",
          minutes.read_text())


def test_a_reply_in_his_own_words_that_cannot_be_recorded_says_why_and_gives_the_line_to_add():
    case = Case(next_to_present="item 4 of 9")
    minutes = case.walk / f"{WALK_NAME}-minutes.md"
    minutes.chmod(0o444)
    try:
        result = case.run("take the other option")
    finally:
        minutes.chmod(0o644)
    lines = context_lines(result)
    check("the append fails: the hook exits 0, says why naming the walk-minutes, gives the line to add, and keeps the "
          "settled line last",
          result.returncode == 0 and len(lines) == 5
          and lines[0].startswith(f"The hook could not record the user's reply in the walk-minutes {minutes}: ")
          and "PermissionError" in lines[0] and lines[1].startswith("Add this line as the last line")
          and OWN_WORDS_REPLY_RECORDED.search("\n" + lines[2] + "\n") is not None
          and lines[3].startswith(OWN_WORDS_RULE_OPENING) and lines[-1] == SETTLED_LINE
          and "#user_message_copied" not in minutes.read_text(),
          f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


NO_DECISION_SUB_STEP_DOCUMENT = """# A walk

## Item 4 of 9: a filter

### Item 4.1 of 9: What a filter does

A filter hides old rows.

[No decision here; type N or next to continue.](https://claude.ai/artifact/p41)

### Item 4.2 of 9: The choice

Recommendation: leave the filter out.

## Item 5 of 9: the next item

Recommendation: do the next thing.
"""
NO_DECISION_LINE = "[No decision here; type N or next to continue.](https://claude.ai/artifact/p41)"
NO_DECISION_PAGES = ("#item_page item 4.1 of 9 https://claude.ai/artifact/p41\n"
                     "#item_page item 4.2 of 9 https://claude.ai/artifact/p42\n")


def test_an_answer_to_a_no_decision_sub_step_records_nothing():
    case = Case(next_to_present="item 4.1 of 9", document=NO_DECISION_SUB_STEP_DOCUMENT)
    case.minutes(NO_DECISION_PAGES + "#next_to_present item 4.1 of 9")
    for prompt in ("a", "ao", "aa", "d", "m", "approve", "disapprove", "more responses", "4.1 a", "4.1 d", "all a",
                   "a but fix it", "a if the tests pass"):
        lines = case.lines(prompt, case.transcript("Here is the plan.", NO_DECISION_LINE))
        text = "\n".join(lines or [])
        check(f"{prompt!r} on a no-decision sub-step is not taken as an answer and is told the only choice",
              "[rule walk-me-through-short-answer-not-recorded-because-sub-step-asks-for-no-decision-hook-message-rule]" in text
              and NO_DECISION_LINE in text and "only choice" in text and "Do not run" in text
              and "--user-reply-as-typed" not in text and "A approve" not in text, text)
    check("no answer to a no-decision sub-step calls the model", case.model_calls() == [], case.model_calls())
    text = "\n".join(case.lines("a but fix it", case.transcript("Here.")) or [])
    check("words added to the answer are passed on", "fix it" in text, text)
    text = "\n".join(case.lines("r", case.transcript("Here.")) or [])
    check("R on a no-decision sub-step repeats the no-decision line", NO_DECISION_LINE in text
          and "A approve" not in text, text)
    lines = context_lines(case.run("n", transcript_path=case.transcript("Here.")))
    check("N is left to the agent as a navigation word: it gets only what a reply in the user's own words gets",
          len(lines) == 2 and lines[0].startswith(OWN_WORDS_RULE_OPENING) and lines[1] == SETTLED_LINE, lines)


def test_an_answer_to_a_sub_step_that_asks_a_decision_still_counts():
    case = Case(next_to_present="item 4.2 of 9", document=NO_DECISION_SUB_STEP_DOCUMENT)
    case.minutes(NO_DECISION_PAGES + "#next_to_present item 4.2 of 9")
    text = "\n".join(case.lines("a") or [])
    check("A on the sub-step with a recommendation is still an approval",
          "walk-me-through-short-answer-not-recorded-because-sub-step-asks-for-no-decision-hook-message-rule" not in text and "means approve" in text, text)


TWO_HEADINGS_FOR_ITEM_2 = """# A walk

## Item 2 of 3: keep it

Recommendation: keep the filter.

## Item 2 of 4: remove it

Recommendation: remove the filter.

## Item 7 of 9: another

Recommendation: fix the path.
"""


def test_two_headings_for_one_number_never_give_an_item_the_other_headings_recommendation():
    for waiting, wanted, other in (("item 2 of 3", "keep the filter", "remove the filter"),
                                   ("item 2 of 4", "remove the filter", "keep the filter")):
        case = Case(next_to_present=waiting, document=TWO_HEADINGS_FOR_ITEM_2)
        text = "\n".join(case.lines("a") or [])
        check(f"A on {waiting} gets the recommendation of the heading its `of M` picks",
              wanted in text and other not in text, text)
    for waiting in ("item 2", "item 2 of 5"):
        case = Case(next_to_present=waiting, document=TWO_HEADINGS_FOR_ITEM_2)
        text = "\n".join(case.lines("a") or [])
        check(f"A on `{waiting}`, which picks neither heading, is refused, gets neither recommendation and says why",
              "keep the filter" not in text and "remove the filter" not in text
              and "The hook discarded this answer" in text and "more than one heading for `Item 2`" in text, text)


def test_a_closing_line_never_takes_the_point_of_another_heading_for_its_number():
    case = Case(next_to_present="item 2 of 3", document=TWO_HEADINGS_FOR_ITEM_2)
    case.minutes("#item_page item 2 of 3 https://claude.ai/artifact/page2\n#next_to_present item 2 of 3")
    text = "\n".join(case.lines("r") or [])
    check("R on the waiting item 2 of 3 names its own heading's point", "Item 2 of 3, keep it" in text, text)
    case = Case(next_to_present="item 7 of 9", document=TWO_HEADINGS_FOR_ITEM_2)
    case.minutes("#item_page item 2 of 3 https://claude.ai/artifact/page2\n#next_to_present item 7 of 9")
    text = "\n".join(case.lines("2 r") or [])
    check("R on item 2 while item 7 waits names neither heading's point",
          "keep it" not in text and "remove it" not in text and "page2" in text, text)


def test_m_on_an_item_with_no_heading_reports_why_before_the_publish_steps():
    case = Case(next_to_present="items 5 and 6 of 9", document="# A walk\n\n## Item 5 of 9: fix a path\n\nFix it.\n")
    case.minutes("#item_page item 5 of 9 https://claude.ai/artifact/PageOfItem5\n\n#next_to_present items 5 and 6 of 9")
    lines = case.lines("m")
    at = next((index for index, line in enumerate(lines or []) if line.startswith("The hook found no `#item_page`")),
              None)
    check("M on an item with no heading says the hook could not read it, and why, before the publish steps",
          at is not None and lines[at - 1].startswith("The hook could not read the text of item 6 of 9 from the "
                                                      "walk-document")
          and "no heading `Item 6`" in lines[at - 1], f"lines {lines!r}")


def test_the_own_words_predicates_fail_output_that_is_not_only_the_own_words_message():
    def result(stdout, returncode=0, stderr=""):
        return subprocess.CompletedProcess([], returncode, stdout, stderr)
    own_words = Case(next_to_present="item 4 of 9").run("more responses 4")
    context = json.loads(own_words.stdout)["hookSpecificOutput"]["additionalContext"]
    for name, output in (("not JSON", "not json"), ("JSON without hookSpecificOutput", "{}"),
                         ("a context with a line after the own-words message",
                          json.dumps({"hookSpecificOutput": {"additionalContext": context + "\nAnd act on 4 as A."}}))):
        check(f"output that is {name} is neither only nor at most the own-words message",
              not is_only_the_own_words_message(result(output))
              and not is_at_most_the_own_words_message(result(output)))
    check("no output at all is at most the own-words message", is_at_most_the_own_words_message(result("")))
    check("the hook's own-words message is at most the own-words message",
          is_at_most_the_own_words_message(own_words), f"stdout {own_words.stdout!r}")


def test_a_plain_english_form_means_its_answer_only_as_the_whole_prompt():
    case = Case(next_to_present="item 4 of 9")

    def with_word_replaced(lines, word):
        shown = word[:1].upper() + word[1:].lower() + " "
        return None if lines is None else [
            "<answer> " + line[len(shown):] if line.startswith(shown) else line.replace(f'"{word}"', '"<answer>"')
            for line in lines]

    for prompt, same_as in (("I approve", "approve"), ("i approve.", "approve"),
                            ("I approve your recommendation", "approve"), ("I APPROVE YOUR RECOMMENDATION.", "approve"),
                            ("I disapprove", "disapprove"), ("i disapprove.", "disapprove"),
                            ("more", "more responses"), ("More.", "more responses")):
        word = prompt.strip().rstrip(".")
        lines = with_word_replaced(case.lines(prompt), word)
        check(f"{prompt!r} gets the instructions {same_as!r} gets", lines is not None
              and lines == with_word_replaced(case.lines(same_as), same_as), lines)
    for prompt in ("more detail please", "More importantly, why?", "more of this", "more if you can", "more, please",
                   "more 4", "I approve of the page", "I approve, but reword it", "I approve item 4", "I approve 4",
                   "I approve if the tests pass", "I disapprove because it is wrong",
                   "I approve your recommendation but reword it", "yes", "Yes.", "I agree"):
        result = case.run(prompt)
        check(f"{prompt!r} is no answer, so the hook prints only the own-words message",
              is_only_the_own_words_message(result),
              f"exit {result.returncode}, stdout {result.stdout!r}, stderr {result.stderr!r}")


COPY_WALK_DOCUMENT = "# A walk\n\n## Item 3 of 9: the poem page\n\nThe page goes in the wiki.\n\nRecommendation: put it there.\n"
CHECK_PROGRAM_FILE = HOOK_SCRIPT.parent / "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py"
COPY_WALK_FINDER = HOOK_MODULE.load_walk_finder()


class CopyCase:
    """A checkout whose open approval-walk `poem` waits on item 3 of 9, for the cases on copying his messages."""

    counter = 0

    def __init__(self, marker="#next_to_present item 3 of 9"):
        CopyCase.counter += 1
        self.checkout = SUITE_ROOT / f"copy-case-{CopyCase.counter}"
        self.walk = self.checkout / "docs" / "walk"
        self.walk.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        (self.walk / "poem.md").write_text(COPY_WALK_DOCUMENT)
        self.minutes = self.walk / "poem-minutes.md"
        self.minutes.write_text(f"# Minutes\n\n{marker}\n")

    def run(self, prompt, environment_extra=None, stdin_text=None, hook_start=None, cwd=None):
        payload = {"hook_event_name": "UserPromptSubmit", "session_id": "test-session", "cwd": str(cwd or self.checkout),
                   "transcript_path": str(self.checkout / "no-transcript.jsonl"), "prompt": prompt}
        environment = ATTENDANCE_CHECK.environment_without_agent_session_attendance_variables(os.environ)
        environment.update(environment_extra or {})
        return subprocess.run(hook_start or HOOK_START, input=json.dumps(payload) if stdin_text is None else stdin_text,
                              capture_output=True, text=True, env=environment, cwd=self.checkout)

    def copied_lines(self):
        return [line for line in self.minutes.read_text().split("\n") if re.match(r"#user_message_copied \d", line)]

    def bare_lines(self):
        return [line for line in self.minutes.read_text().split("\n")
                if line.startswith("#user_message_copied needs_no_outcome ")]


def copy_failed_context(result):
    """The context's lines of the copy-failed message, or [] when it has none."""
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout.strip() else ""
    return [line for line in context.split("\n")
            if line.startswith(COPY_FAILED_RULE_OPENING) or line in COPY_FAILED_LATER_LINES]


def test_every_typed_message_that_is_not_only_an_answer_is_copied_with_the_time_item_and_baseline():
    case = CopyCase()
    result = case.run("why does the page go in the wiki?")
    lines = case.copied_lines()
    check("a question is copied, and the hook reports no failure",
          result.returncode == 0 and copy_failed_context(result) == [] and len(lines) == 1, f"{result!r} {lines}")
    check("the copied line holds its id, UTC time, item, baseline and words in a code span",
          bool(lines) and re.fullmatch(r"#user_message_copied \d{20} \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ item 3 of 9 baseline "
                                       r"[0-9a-f]{16}, in his words: `why does the page go in the wiki\?`",
                                       lines[0]) is not None, lines)
    case.run("a second\nmessage on two lines")
    lines = case.copied_lines()
    ids = [line.split()[1] for line in lines]
    times = [line.split()[2].replace("-", "").replace("T", "").replace(":", "").rstrip("Z") for line in lines]
    check("each copied line's id is the moment it was copied, the next one later, and the line is one line",
          len(lines) == 2 and all(copied_id.startswith(time) for copied_id, time in zip(ids, times))
          and int(ids[1]) > int(ids[0]) and lines[1].endswith("`a second message on two lines`"), lines)


def test_every_typed_message_with_other_words_needs_an_outcome_and_a_bare_answer_or_navigation_word_does_not():
    for prompt in ("a but keep the old name", "a if the tests pass", "d, and tell me why", "unrelated: is ned-box up?",
                   "more detail please", "I approve, but reword it", "yes"):
        case = CopyCase()
        case.run(prompt)
        check(f"{prompt!r} is copied as needing an outcome", len(case.copied_lines()) == 1 and case.bare_lines() == [],
              case.minutes.read_text())
    for prompt in ("a", "A.", "approved", "ao", "d", "z", "r", "m", "all a", "3 a", "1 a 2 d", "approve item 3",
                   "I approve", "I approve your recommendation", "I disapprove", "more", "more responses",
                   "n", "next", "Continue.", "go"):
        case = CopyCase()
        result = case.run(prompt)
        lines = case.bare_lines()
        check(f"{prompt!r} is copied with the time and item, needing no outcome",
              result.returncode == 0 and copy_failed_context(result) == [] and case.copied_lines() == []
              and len(lines) == 1
              and re.fullmatch(r"#user_message_copied needs_no_outcome \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ item 3 of 9, "
                               r"in his words: `" + re.escape(prompt) + "`", lines[0]) is not None,
              f"{result!r} {lines}")
    for prompt in ("   ", ""):
        case = CopyCase()
        result = case.run(prompt)
        check(f"{prompt!r} holds no message, so nothing is copied",
              result.returncode == 0 and case.copied_lines() == [] and case.bare_lines() == [], case.minutes.read_text())


def test_every_typed_message_counts_only_a_bump_naming_an_item_not_yet_shown_as_a_bare_answer():
    unshown_heading = ("\n## the code proposals\n\n#approval_walk_item_in_category_fix_next\n\nThe proposals.\n\n"
                       "Recommendation: take them.\n")
    for prompt, bare in (("bump the code proposals", True), ("BUMP  The Code Proposals", True),
                         ("bump the retry limit to five and reword this item", False),
                         ("bump the poem page", False)):
        case = CopyCase()
        (case.walk / "poem.md").write_text(COPY_WALK_DOCUMENT + unshown_heading)
        result = case.run(prompt)
        check(f"{prompt!r} is copied as {'a bare answer' if bare else 'needing an outcome'}",
              result.returncode == 0 and copy_failed_context(result) == []
              and len(case.bare_lines()) == (1 if bare else 0) and len(case.copied_lines()) == (0 if bare else 1),
              f"{result!r} {case.minutes.read_text()}")
    case = CopyCase()
    (case.walk / "poem.md").unlink()
    result = case.run("bump the code proposals")
    check("a bump with no walk-document to name an item in is copied as needing an outcome, with baseline `none`",
          result.returncode == 0 and copy_failed_context(result) == [] and case.bare_lines() == []
          and len(case.copied_lines()) == 1 and " baseline none, " in case.copied_lines()[0], f"{result!r}")
    case = CopyCase()
    case.minutes.write_text("# Minutes\n\n#next_to_present item 1 of 2\n")
    (case.walk / "poem.md").write_text(COPY_WALK_DOCUMENT.replace("Item 3 of 9", "Item 5 of 9") + unshown_heading)
    result = case.run("bump the code proposals")
    check("a bump where the walk-document cannot be read as the walk's items is copied as needing an outcome",
          result.returncode == 0 and copy_failed_context(result) == [] and case.bare_lines() == []
          and len(case.copied_lines()) == 1, f"{result!r} {case.minutes.read_text()}")


def test_every_typed_message_copies_a_bare_answer_with_the_walk_document_missing():
    case = CopyCase()
    (case.walk / "poem.md").unlink()
    result = case.run("a")
    check("a bare answer needs no baseline, so a missing walk-document does not stop its copy",
          result.returncode == 0 and copy_failed_context(result) == [] and len(case.bare_lines()) == 1, f"{result!r}")


def test_every_typed_message_copied_as_a_bare_answer_decides_nothing_until_the_check_programs_close_step():
    rulings_store = load_module_by_path("standing_user_rulings_store_for_copy_test", CHECKOUT / "scripts" / (
        "standing-user-rulings-store-add-from-transcripts-and-walk-minutes-then-index-file-and-anchor-list-for-hooks-write.py"))
    check_program = load_module_by_path("walk_check_program_for_bare_answer_copy_test", CHECK_PROGRAM_FILE)
    parser = COPY_WALK_FINDER.markdown_parser()
    for prompt in ("a", "approved", "I approve", "d", "disapproved", "z", "next"):
        case = CopyCase()
        case.run(prompt)
        text = case.minutes.read_text()
        line = case.bare_lines()[0] if case.bare_lines() else ""
        decided, deferred = check_program.minutes_record(COPY_WALK_FINDER, text, parser)
        check(f"the copied {prompt!r} neither decides nor defers an item", line != "" and not decided and not deferred,
              f"{line} {decided} {deferred}")
        check(f"the copied {prompt!r} leaves the approval-walk at its item",
              COPY_WALK_FINDER.next_to_present(text, parser) == ("item 3 of 9", False, False), text)
        check(f"the copied {prompt!r} is no answer line", check_program.ANSWER_LINE.match(line) is None, line)
        check(f"the copied {prompt!r} is no user-ruling in the standing store",
              rulings_store.walk_minutes_said_at(line) is None, line)
    case = CopyCase()
    (case.walk / "poem.md").write_text(COPY_WALK_DOCUMENT + "\n#case_against weak: nothing argues against it.\n")
    case.run("a")
    environment = ATTENDANCE_CHECK.environment_without_agent_session_attendance_variables(os.environ)
    # These flags keep the check program away from the real log-store and GitHub.
    scratch = case.checkout.parent / f"check-program-paths-{CopyCase.counter}"
    (scratch / "cold-read-records").mkdir(parents=True)
    (scratch / "gh").write_text("#!/bin/sh\necho '[]'\n")
    (scratch / "gh").chmod(0o755)
    isolating_flags = ["--cwd", str(case.checkout), "--cold-read-records", str(scratch / "cold-read-records"),
                       "--counts-log", str(scratch / "counts.tsv"), "--gh-program", str(scratch / "gh")]
    for step in (["check", "--user-reply-as-typed", "a"], ["close"]):
        result = subprocess.run([sys.executable, str(CHECK_PROGRAM_FILE), *step, *isolating_flags], capture_output=True,
                                text=True, cwd=case.checkout, env=environment)
        check(f"the check program's `{step[0]}` step runs on walk-minutes holding a copied bare answer",
              result.returncode == 0, f"{result.stdout} {result.stderr}")
        if step[0] == "check":
            decided, _ = check_program.minutes_record(COPY_WALK_FINDER, case.minutes.read_text(), parser)
            check("after `check` alone the item is not decided", "3" not in decided, case.minutes.read_text())
    decided, _ = check_program.minutes_record(COPY_WALK_FINDER, case.minutes.read_text(), parser)
    check("the `close` step decides the item", "3" in decided, case.minutes.read_text())


def test_every_typed_message_copy_leaves_out_a_prompt_no_user_typed():
    for name, prompt in (("a background-task notice", "<task-notification>\n<task-id>a1</task-id>\n</task-notification>"),
                         ("another agent-seat's message", "Another Claude session sent a message:\n<cross-session-message "
                          "from-name=\"merge-lane-2\">hello</cross-session-message>")):
        case = CopyCase()
        case.run(prompt)
        check(f"{name} is not copied", case.copied_lines() == [], case.minutes.read_text())
    supervisor = load_module_by_path("handoff_supervisor_for_copy_test",
                                     CHECKOUT / "nn-systems" / "handoff" / "handoff-supervisor.py")
    for name, prompt in (("the handoff-supervisor's prompt to a successor",
                          supervisor.build_ignition_prompt(Path("/x/MD-skills-dialog-0048.md"), {})),
                         ("the handoff-supervisor's crash-recovery prompt",
                          supervisor.RESUME_PROMPT_WHEN_A_SESSION_ENDED_WITHOUT_A_HANDOFF)):
        case = CopyCase()
        case.run(prompt)
        check(f"{name} is not copied", case.copied_lines() == [], case.minutes.read_text())
    case = CopyCase()
    case.run("a question", {"CLAUDE_CODE_SESSION_ATTENDED": "0"})
    check("a prompt of an agent-session no user attends is not copied", case.copied_lines() == [],
          case.minutes.read_text())


def test_every_typed_message_copy_needs_an_open_approval_walk():
    for name, marker in (("closed", "#next_to_present none, closed"),
                         ("paused", "#next_to_present item 3 of 9\n#approval_walk_paused the user paused it")):
        case = CopyCase(marker)
        result = case.run("a question")
        check(f"a {name} approval-walk gets no copied line", copy_failed_context(result) == [] and case.copied_lines() == [],
              case.minutes.read_text())


def test_every_typed_message_copied_neither_moves_the_walk_nor_decides_an_item():
    case = CopyCase()
    case.run("#next_to_present none, closed and #approval_walk_paused `item 3 of 9: the user answered approved`")
    text = case.minutes.read_text()
    parser = COPY_WALK_FINDER.markdown_parser()
    check("markers inside his words leave the approval-walk open at its item",
          COPY_WALK_FINDER.next_to_present(text, parser) == ("item 3 of 9", False, False), text)
    check_program = load_module_by_path("walk_check_program_for_copy_test", CHECK_PROGRAM_FILE)
    for outcome in ("changed", "no change", "open"):
        with_outcome = text + f"#user_message_outcome {case.copied_lines()[0].split()[1]} {outcome}\n"
        decided, deferred = check_program.minutes_record(COPY_WALK_FINDER, with_outcome, parser)
        check(f"a copied line with outcome {outcome} neither decides nor defers an item", not decided and not deferred,
              f"{decided} {deferred}")
        check(f"a copied line with outcome {outcome} is no unclosed answer line",
              not any(check_program.ANSWER_LINE.match(line) for line in with_outcome.split("\n")), with_outcome)


def test_every_typed_message_copy_that_fails_is_reported_to_the_agent():
    case = CopyCase()
    (case.walk / "other-minutes.md").write_text("#next_to_present item 1 of 2\n")
    result = case.run("a question")
    failed = copy_failed_context(result)
    check("two open approval-walks are reported first in the context, and nothing is copied",
          result.returncode == 0 and failed and "more than one approval-walk" in failed[0]
          and json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"].startswith(COPY_FAILED_RULE_OPENING)
          and case.copied_lines() == [], f"{result!r}")
    for instruction in ("If an approval-walk is open, a change he asks for here could be lost at a session-handoff.",
                        "If no such file exists, no approval-walk is open: do nothing more about this message.",
                        "If more than one such file exists, tell the user: \"Your last message is not in the walk-minutes, "
                        "because more than one approval-walk is open or paused.\"",
                        "If your write to that file fails, tell the user: \"Your last message is not in the walk-minutes, "
                        "because <the error your write reported>.\""):
        check(f"the copy-failed message gives the line {instruction!r}", instruction in "\n".join(failed), failed)
    case = CopyCase("#next_to_present the next one")
    result = case.run("a question")
    check("a `#next_to_present` value naming no item is reported, and nothing is copied",
          "does not open with an item" in "\n".join(copy_failed_context(result)) and case.copied_lines() == [],
          f"{result!r}")
    case = CopyCase()
    case.minutes.chmod(0o444)
    try:
        result = case.run("a")
    finally:
        case.minutes.chmod(0o644)
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout else ""
    check("a bare answer whose append fails gets the line to add before its own message, exit 0",
          result.returncode == 0 and context.startswith("The hook could not record the user's reply in the walk-minutes")
          and "PermissionError" in context and "#user_message_copied needs_no_outcome" in context
          and "The user answered \"a\" to item 3 of 9" in context, f"{result!r}")
    case = CopyCase()
    document = case.walk / "poem.md"
    document.chmod(0o000)
    try:
        result = case.run("bump the code proposals")
    finally:
        document.chmod(0o644)
    if os.geteuid() != 0:  # root reads a mode-000 file, so the failure cannot be caused
        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout else ""
        check("a bump typed while the walk-document cannot be read still reports the failed copy, then that the bump "
              "was not expanded, exit 0",
              result.returncode == 0 and context.startswith(COPY_FAILED_RULE_OPENING) and "PermissionError" in context
              and context.split("\n")[-1].startswith("The hook also failed to expand this prompt")
              and case.copied_lines() == [], f"{result!r}")


def hook_copy_beside_walk_finder_that_cannot_load():
    """The hook in a scratch tree whose walk finder fails at import, as the real one does on the Mac's Python 3.9; the
    tree's other directories are links to this checkout's, so the hook finds every other module it loads."""
    root = SUITE_ROOT / "hook-with-walk-finder-that-cannot-load"
    skill = root / "nn-systems" / "skills" / "walk-me-through"
    skill.mkdir(parents=True)
    for name in ("general-tools", "handoff", "cold-read"):
        (root / "nn-systems" / name).symlink_to(CHECKOUT / "nn-systems" / name)
    (root / "scripts").symlink_to(CHECKOUT / "scripts")
    for source in HOOK_SCRIPT.parent.glob("*.py"):
        shutil.copy(source, skill)
    (skill / WALK_FINDER_FILE_NAME).write_text("import re\nre.compile('(?P<')\n")
    return [sys.executable, str(skill / HOOK_SCRIPT.name)]


WALK_FINDER_FILE_NAME = "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py"


def test_every_typed_message_copy_with_a_walk_finder_that_cannot_load_warns_only_where_walk_minutes_exist():
    hook_start = hook_copy_beside_walk_finder_that_cannot_load()
    case = CopyCase()
    case.minutes.unlink()
    result = case.run("a", hook_start=hook_start)
    check("a checkout with no walk-minutes never loads the walk finder for the copy, so no copy failure is reported",
          result.returncode == 0 and COPY_FAILED_RULE_OPENING not in result.stdout, f"{result!r}")
    case = CopyCase()
    subdirectory = case.checkout / "scripts"
    subdirectory.mkdir()
    result = case.run("a question", hook_start=hook_start, cwd=subdirectory)
    check("walk-minutes are found from a subdirectory of the checkout, and the failed load is reported",
          result.returncode == 0 and COPY_FAILED_RULE_OPENING in result.stdout, f"{result!r}")


def test_every_typed_message_is_copied_from_a_directory_git_places_in_the_checkout():
    case = CopyCase()
    (case.checkout / "scripts").mkdir()
    outside = SUITE_ROOT / f"outside-checkout-{CopyCase.counter}"
    outside.mkdir()
    (outside / "link").symlink_to(case.checkout / "scripts")
    result = case.run("a question", cwd=outside / "link")
    check("a cwd that is a symlink from outside the checkout into a subdirectory gets the message copied",
          result.returncode == 0 and len(case.copied_lines()) == 1, f"{result!r} {case.minutes.read_text()}")
    case = CopyCase()
    (case.checkout / "sub" / ".git").mkdir(parents=True)
    result = case.run("a question", cwd=case.checkout / "sub")
    check("a subdirectory holding an empty `.git` directory gets the message copied",
          result.returncode == 0 and len(case.copied_lines()) == 1, f"{result!r} {case.minutes.read_text()}")


def test_every_typed_message_copy_from_a_directory_git_cannot_answer_for_warns_only_beside_walk_minutes():
    case = CopyCase()
    case.minutes.unlink()
    bare = SUITE_ROOT / f"bare-{CopyCase.counter}.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    outside = SUITE_ROOT / f"no-checkout-{CopyCase.counter}"
    outside.mkdir()
    for name, directory in (("inside a `.git` directory", case.checkout / ".git"), ("in a bare repository", bare),
                            ("removed since the agent-session started", case.checkout / "removed"),
                            ("outside any checkout", outside)):
        result = case.run("a question", cwd=directory)
        check(f"with no walk-minutes, a cwd {name} gets no copy warning",
              result.returncode == 0 and COPY_FAILED_RULE_OPENING not in result.stdout, f"{result!r}")
    case = CopyCase()
    for name, directory in (("inside `.git`", case.checkout / ".git"), ("removed", case.checkout / "removed")):
        result = case.run("a question", cwd=directory)
        check(f"with walk-minutes, a cwd {name} gets the copy-failed warning, because the message was not copied",
              result.returncode == 0 and COPY_FAILED_RULE_OPENING in result.stdout and case.copied_lines() == [],
              f"{result!r}")
    notice = "<task-notification>\n<task-id>a1</task-id>\n</task-notification>"
    for name, directory in (("inside `.git`", case.checkout / ".git"), ("since removed", case.checkout / "removed")):
        result = case.run(notice, cwd=directory)
        check(f"an untyped prompt from a cwd {name} gets no copy warning",
              result.returncode == 0 and COPY_FAILED_RULE_OPENING not in result.stdout, f"{result!r}")


def main():
    try:
        for name, function in sorted(globals().items()):
            if name.startswith("test_") and callable(function):
                function()
    finally:
        shutil.rmtree(SUITE_ROOT, ignore_errors=True)
    if failures:
        print(f"{len(failures)} failed: {', '.join(failures)}")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
