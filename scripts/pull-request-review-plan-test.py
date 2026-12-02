#!/usr/bin/env python3
"""Check review tiers, fix rounds, agent text, GitHub reads and brief skeletons.

Real git commits and merges live only in a TemporaryDirectory. A stand-in gh
answers each of the four read shapes from JSON control files and logs argv;
no case reaches GitHub or runs git against the checkout holding this suite.
Subprocess cases exercise the command line and JSON/text contracts. Imported
unit cases check fences, normalized syntax trees and diff hunk line ranges.

Run: python3 scripts/pull-request-review-plan-test.py
Prints one line per case and exits non-zero if any case fails.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest.mock
from pathlib import Path

# Importing these files must not create files in the real checkout either.
sys.dont_write_bytecode = True
_removal_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).with_name("git-redirecting-environment-removal-test-fixture.py"))
_removal_module = importlib.util.module_from_spec(_removal_spec)
_removal_spec.loader.exec_module(_removal_module)
_removal_module.remove_git_redirecting_environment_variables_from_this_process()

REVIEW_PLAN_SCRIPT = Path(__file__).resolve().with_name("pull-request-review-plan.py")
CONTROL_DIRECTORY_VARIABLE = "PULL_REQUEST_REVIEW_PLAN_TEST_CONTROL_DIRECTORY"
FIXTURE_PULL_REQUEST_NUMBER = 852
FIXTURE_GITHUB_REPOSITORY = "fixture-owner/fixture-repository"
CHECK_FAILURE_NAMES = []
# Above the review plan's own 60 s limit on each git and gh call, so its timeout refusal can be seen,
# and below run-all-test-suites.py's 600 s per-suite floor, so a hang is named by its call.
FIXTURE_SUBPROCESS_TIMEOUT_SECONDS = 120

_review_plan_spec = importlib.util.spec_from_file_location("pull_request_review_plan", REVIEW_PLAN_SCRIPT)
review_plan_module = importlib.util.module_from_spec(_review_plan_spec)
_review_plan_spec.loader.exec_module(review_plan_module)

STAND_IN_GITHUB_SOURCE = f'''#!/usr/bin/env python3
import json
import os
import pathlib
import sys
control_directory = pathlib.Path(os.environ[{CONTROL_DIRECTORY_VARIABLE!r}])
arguments = sys.argv[1:]
with (control_directory / "calls.jsonl").open("a", encoding="utf-8") as call_log:
    call_log.write(json.dumps(arguments) + "\\n")
# A replaced pull request's answers sit in files named for its number. Answers listed in
# pull-request-answers-in-order.json are given first, one per read of the pull request.
answers_in_order = control_directory / "pull-request-answers-in-order.json"
if arguments[:2] == ["pr", "view"] and answers_in_order.exists() and json.loads(answers_in_order.read_text()):
    answers = json.loads(answers_in_order.read_text())
    answers_in_order.write_text(json.dumps(answers[1:]))
    sys.stdout.write(answers[0]["stdout"])
    sys.stderr.write(answers[0].get("stderr", ""))
    sys.exit(answers[0].get("exit_code", 0))
if arguments[:2] == ["pr", "view"]:
    control_name = "pull-request.json"
    if (control_directory / f"pull-request-{{arguments[2]}}.json").exists():
        control_name = f"pull-request-{{arguments[2]}}.json"
elif arguments[:3] == ["api", "--paginate", "--slurp"] and arguments[-1].endswith("/reviews"):
    control_name = "reviews.json"
    replaced_reviews = f"reviews-{{arguments[-1].split('/')[-2]}}.json"
    if (control_directory / replaced_reviews).exists():
        control_name = replaced_reviews
elif arguments[:3] == ["api", "--paginate", "--slurp"] and arguments[-1].endswith("/comments"):
    control_name = "comments.json"
elif len(arguments) == 2 and arguments[0] == "api" and "/branches/" in arguments[1]:
    control_name = "branch.json"
else:
    sys.stderr.write("unexpected gh call shape\\n")
    sys.exit(91)
response = json.loads((control_directory / control_name).read_text(encoding="utf-8"))
sys.stdout.write(response["stdout"])
sys.stderr.write(response.get("stderr", ""))
sys.exit(response.get("exit_code", 0))
'''

FAILING_GIT_ARGUMENTS_VARIABLE = "PULL_REQUEST_REVIEW_PLAN_TEST_FAILING_GIT_ARGUMENTS"
REAL_GIT_VARIABLE = "PULL_REQUEST_REVIEW_PLAN_TEST_REAL_GIT"
# Fails as a broken repository does when the git subcommand after -C is the first
# listed argument and every other listed argument appears among its arguments, in
# any order, and runs the real git for every other call.
STAND_IN_FAILING_GIT_SOURCE = f'''#!/usr/bin/env python3
import json
import os
import sys
failing = json.loads(os.environ[{FAILING_GIT_ARGUMENTS_VARIABLE!r}])
if sys.argv[1] == "-C" and sys.argv[3] == failing[0] and all(argument in sys.argv[4:] for argument in failing[1:]):
    sys.stderr.write("fatal: injected repository failure\\n")
    sys.exit(128)
os.execv(os.environ[{REAL_GIT_VARIABLE!r}], ["git", *sys.argv[1:]])
'''

BASELINE_FILE_CONTENTS = {
    "docs/review-note.md": "A prose heading\n\nOld prose.\n\n```python\nprint('old')\n```\n",
    "operative-note.md": "Old prose outside docs.\n",
    "scripts/example-program.py": '"""Old module documentation."""\n# Old comment\n\ndef show_value():\n    """Old function documentation."""\n    print("old")\n    return 1\n',
    "scripts/example-program-test.py": 'EXPECTED = "old"\nassert EXPECTED\n',
    "scripts/guard-example.py": 'REFUSED_GIT_SUBCOMMANDS = ["push", "reset"]\n\ndef refused(c):\n    return c in REFUSED_GIT_SUBCOMMANDS\n',
    "scripts/pattern-example.py": 'import re\nPATTERN = re.compile(r"^git push\\b")\nLIMIT = 1\n',
    ".claude/guard-hooks/example-hook.py": 'print("old")\n',
    ".claude/guard-hooks/example-hook-test.py": 'print("old")\n',
    ".claude/guard-hooks/synthetic-keystroke-guard-hook.py": 'print("old")\n',
    "scripts/registered-example-hook.py": 'print("old")\n',
    ".claude/settings.json": json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"command": 'python3 "$CLAUDE_PROJECT_DIR"/scripts/registered-example-hook.py'}]}]}}) + "\n",
    "scripts/sibling-program.py": 'print("old")\n',
    "scripts/sibling-program-test.py": 'assert True\n',
    "scripts/nested-program.py": 'print("old")\n',
    "scripts/tests/nested-program-test.py": 'assert True\n',
    "nn-systems/example/parent-program.py": 'print("old")\n',
    "nn-systems/tests/parent-program-test.py": 'assert True\n',
    "scripts/agent-messages.py": '"""Old help.\nHelp details.\n"""\nimport sys\nHELP_TEXT = __doc__\nCHECK_ADVICE = "Old advice ``` marker"\n\ndef show_message(name):\n    print(f"Old message for {name}", "unchanged", file=sys.stderr)\n    raise ValueError("Old failure")\n',
    "scripts/agent-messages-test.py": 'print("Old test message")\n',
    "docs/plain-note.txt": "Old note.\n",
    "conflicting-example.txt": "base\n",
}


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + (f": {detail}" if not condition else ""))
    if not condition:
        CHECK_FAILURE_NAMES.append(name)


class ReviewPlanTemporaryRepositoryFixture:
    """One disposable repository, reset to its baseline between independent cases."""

    def __init__(self, temporary_directory):
        self.repository = temporary_directory / "repository"
        self.repository.mkdir()
        self.control_directory = temporary_directory / "github-control"
        self.control_directory.mkdir()
        self.binary_directory = temporary_directory / "bin"
        self.binary_directory.mkdir()
        # A space, an apostrophe, a dollar sign, a backtick and a double quote in the name: each printed
        # command must shell-quote its target, and double quotes would leave $, ` and " live.
        self.message_target_temporary_directory = temporary_directory / "message target temporary directory's $HOME `id` \"q\""
        self.message_target_temporary_directory.mkdir()
        stand_in_path = self.binary_directory / "gh"
        stand_in_path.write_text(STAND_IN_GITHUB_SOURCE, encoding="utf-8")
        stand_in_path.chmod(0o755)
        self.environment = {**os.environ,
                            "PATH": str(self.binary_directory) + os.pathsep + os.environ["PATH"],
                            CONTROL_DIRECTORY_VARIABLE: str(self.control_directory),
                            "TMPDIR": str(self.message_target_temporary_directory),
                            "PYTHONDONTWRITEBYTECODE": "1"}
        self.git_command("init", "-q", "-b", "main")
        for path, content in BASELINE_FILE_CONTENTS.items():
            self.write_fixture_file(path, content)
        self.base_head = self.commit_fixture_changes("baseline")
        self.git_command("update-ref", "refs/remotes/origin/main", self.base_head)
        self.configure_github_answers(self.base_head)

    def git_command(self, *arguments, expected_exit=0):
        result = subprocess.run(
            ["git", "-C", str(self.repository), "-c", "user.name=Review plan fixture",
             "-c", "user.email=review-plan@nedschorus.invalid", "-c", "core.hooksPath=/dev/null", *arguments],
            env=self.environment, capture_output=True, text=True, timeout=FIXTURE_SUBPROCESS_TIMEOUT_SECONDS)
        if result.returncode != expected_exit:
            raise AssertionError(f"fixture git {arguments} exited {result.returncode}: {result.stderr}\n{result.stdout}")
        return result.stdout.strip()

    def write_fixture_file(self, path, content):
        destination = self.repository / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")

    def commit_fixture_changes(self, message):
        self.git_command("add", "-A")
        self.git_command("commit", "-q", "-m", message)
        return self.git_command("rev-parse", "HEAD")

    def commit_fixture_changes_allowing_empty(self, message):
        self.git_command("commit", "-q", "--allow-empty", "-m", message)
        return self.git_command("rev-parse", "HEAD")

    def reset_fixture_to_base(self):
        self.git_command("checkout", "-q", "--detach", self.base_head)
        self.git_command("reset", "--hard", self.base_head)
        self.git_command("clean", "-fdq")
        self.git_command("update-ref", "refs/remotes/origin/main", self.base_head)
        self.configure_github_answers(self.base_head)

    def set_github_response(self, control_name, payload=None, *, stdout=None, exit_code=0, stderr=""):
        response = {"stdout": json.dumps(payload) if stdout is None else stdout,
                    "exit_code": exit_code, "stderr": stderr}
        (self.control_directory / control_name).write_text(json.dumps(response), encoding="utf-8")

    def configure_github_answers(self, head, *, author="someone-else", reviews=None, comments=None,
                                 live_base=None, state="OPEN", merge_commit=None, base_branch="main",
                                 description="Plain description.", mergeable="MERGEABLE"):
        self.set_github_response("pull-request.json", fixture_pull_request(
            head, author=author, state=state, merge_commit=merge_commit, base_branch=base_branch,
            description=description, mergeable=mergeable))
        (self.control_directory / "pull-request-answers-in-order.json").unlink(missing_ok=True)
        self.set_github_response("reviews.json", reviews if reviews is not None else [[]])
        self.set_github_response("comments.json", comments if comments is not None else [[]])
        self.set_github_response("branch.json", {"commit": {"sha": live_base or self.base_head}})

    def run_review_plan(self, *extra_arguments, json_output=True, environment=None,
                        pull_requests=(FIXTURE_PULL_REQUEST_NUMBER,)):
        return subprocess.run(
            [sys.executable, str(REVIEW_PLAN_SCRIPT),
             *(word for number in pull_requests for word in ("--pull-request", str(number))),
             "--repository", str(self.repository), "--github-repository", FIXTURE_GITHUB_REPOSITORY,
             *(["--json"] if json_output else []), *extra_arguments],
            env=environment or self.environment, capture_output=True, text=True, timeout=FIXTURE_SUBPROCESS_TIMEOUT_SECONDS)

    def run_review_plan_with_git_failing_on(self, *failing_arguments):
        stand_in_directory = self.repository.parent / "failing-git-bin"
        stand_in_directory.mkdir(exist_ok=True)
        stand_in_path = stand_in_directory / "git"
        stand_in_path.write_text(STAND_IN_FAILING_GIT_SOURCE, encoding="utf-8")
        stand_in_path.chmod(0o755)
        return self.run_review_plan(environment={
            **self.environment, "PATH": str(stand_in_directory) + os.pathsep + self.environment["PATH"],
            FAILING_GIT_ARGUMENTS_VARIABLE: json.dumps(list(failing_arguments)),
            REAL_GIT_VARIABLE: shutil.which("git", path=self.environment["PATH"])})

    def read_review_plan(self):
        result = self.run_review_plan()
        if result.returncode:
            raise AssertionError(f"review plan exited {result.returncode}: {result.stderr}")
        return json.loads(result.stdout)

    def plan_for_changed_file(self, path, content, description="Plain description."):
        self.reset_fixture_to_base()
        self.write_fixture_file(path, content)
        head = self.commit_fixture_changes("change " + path)
        self.configure_github_answers(head, description=description)
        return self.read_review_plan()


def fixture_pull_request(head, *, author="someone-else", state="OPEN", merge_commit=None, base_branch="main",
                         description="Plain description.", mergeable="MERGEABLE"):
    return {"number": FIXTURE_PULL_REQUEST_NUMBER, "title": "Compute a review plan",
            "url": "https://github.com/fixture-owner/fixture-repository/pull/852",
            "state": state, "author": {"login": author}, "headRefOid": head,
            "baseRefName": base_branch, "mergeCommit": {"oid": merge_commit} if merge_commit else None,
            "body": description, "mergeable": mergeable}


def fixture_review(review_id, head, *, state="COMMENTED", submitted_at="2026-01-01T00:00:00Z"):
    return {"id": review_id, "node_id": f"REVIEW_node_{review_id}", "user": {"login": "fixture-reviewer"},
            "state": state, "commit_id": head, "submitted_at": submitted_at}


def refusal_has_expected_prefix(result):
    return result.returncode == 1 and result.stderr.startswith("pull-request-review-plan: ")


def content_refusal_has_expected_prefix(result):
    return (result.returncode == review_plan_module.PULL_REQUEST_CONTENT_REFUSAL_EXIT_STATUS
            and result.stderr.startswith("pull-request-review-plan: "))


def run_unit_cases():
    with tempfile.TemporaryDirectory(prefix="pull-request-review-plan-parser-missing-") as directory:
        stand_in = Path(directory) / "markdown-parser-missing-stand-in.py"
        load_log = Path(directory) / "markdown-parser-load-attempts.log"
        stand_in.write_text(
            "class MarkdownParserMissing(Exception):\n"
            "    def __init__(self, install_output):\n"
            "        super().__init__(install_output)\n"
            "        self.install_output = install_output\n"
            "def markdown_parser():\n"
            f"    with open({str(load_log)!r}, 'a') as log:\n"
            "        log.write('load\\n')\n"
            "    raise MarkdownParserMissing('pip: no network')\n")

        def requested_or_refusal(description):
            try:
                return review_plan_module.markdown_paths_whose_code_the_description_asks_to_review(description)
            except review_plan_module.ReviewPlanRefusal as error:
                return str(error)
        real_module_path = review_plan_module.MARKDOWN_PARSER_MODULE
        review_plan_module.MARKDOWN_PARSER_MODULE = stand_in
        try:
            try:
                without_request = review_plan_module.markdown_paths_whose_code_the_description_asks_to_review(
                    "Fix a typo.")
            except review_plan_module.ReviewPlanRefusal as error:
                without_request = str(error)
            try:
                review_plan_module.markdown_paths_whose_code_the_description_asks_to_review(
                    "#pull_request_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`")
                refusal = None
            except review_plan_module.ReviewPlanRefusal as error:
                refusal = str(error)
            try:
                review_plan_module.markdown_paths_whose_code_the_description_asks_to_review(
                    "#pull_**request**_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`")
                emphasis_refusal = None
            except review_plan_module.ReviewPlanRefusal as error:
                emphasis_refusal = str(error)
            load_attempts_before_empty_body = load_log.read_text().count("load") if load_log.exists() else 0
            empty_body = requested_or_refusal("")
            empty_body_load_attempts = (load_log.read_text().count("load") if load_log.exists() else 0) - load_attempts_before_empty_body
            split_by_markup = {
                spelling: requested_or_refusal(request) for spelling, request in (
                    ("a link", "#pull_[request](x)_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`"),
                    ("an inline HTML tag", "#pull_<b>request</b>_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`"))}
        finally:
            review_plan_module.MARKDOWN_PARSER_MODULE = real_module_path
        check("an empty description asks for nothing and tries to load no Markdown parser",
              empty_body == set() and empty_body_load_attempts == 0, (empty_body, empty_body_load_attempts))
        for spelling, outcome in split_by_markup.items():
            check(f"a request hashtag split by {spelling} refuses the plan, not skips it, when the Markdown parser cannot be loaded",
                  isinstance(outcome, str) and "could not be loaded" in outcome, outcome)
        check("a description without the request hashtag asks for nothing even when the Markdown parser cannot be loaded",
              without_request == set(), without_request)
        check("a Markdown parser that cannot be loaded refuses the plan and passes on the install output",
              refusal is not None and "pip: no network" in refusal and "could not be loaded" in refusal, refusal)
        check("a request hashtag split by emphasis refuses the plan, not skips it, when the Markdown parser cannot be loaded",
              emphasis_refusal is not None and "could not be loaded" in emphasis_refusal, emphasis_refusal)
    for spelling, escaped_request in (
            ("emphasis inside it", "#pull_**request**_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`"),
            ("a backslash escape", "#pull\\_request_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`"),
            ("a character reference", "&#35;pull_request_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`"),
            ("a named character reference", "&num;pull&lowbar;request_review_plan_markdown_file_code_codex_review_tier_request `docs/a.md`")):
        requested = review_plan_module.markdown_paths_whose_code_the_description_asks_to_review(escaped_request)
        check(f"a request hashtag written with {spelling} is read as the request", requested == {"docs/a.md"}, requested)
    fence_source = "prose\n  ````python\nvalue\n```\n~~~~\n ```` \nend\n~~~sh\nlast\n"
    check("fence detection includes openers, closers and unclosed blocks",
          review_plan_module.fenced_code_block_line_numbers_in_markdown(fence_source) == {2, 3, 4, 5, 6, 8, 9})
    check("fence detection distinguishes tildes from backticks",
          review_plan_module.fenced_code_block_line_numbers_in_markdown("~~~\n```\n~~~~\nprose\n") == {1, 2, 3})
    normalized = review_plan_module.normalized_syntax_tree_dump_without_docstrings_or_tool_message_to_agent_strings
    old_source = '"""module old"""\nclass Example:\n    """class old"""\n    async def show(self, x):\n        """function old"""\n        print(f"old {x}", "old " + x)\n'
    new_source = old_source.replace("old", "new") + "# a comment\n"
    check("normalized AST ignores docstrings, comments, printed f-string constant parts and printed + chain pieces",
          normalized(old_source) == normalized(new_source))
    check("normalized AST preserves behaviour and f-string expressions",
          normalized(old_source) != normalized(old_source.replace("{x}", "{x + 1}")))
    behaviour_string_cases = [
        ("a command list element", 'REFUSED_GIT_SUBCOMMANDS = ["push", "reset"]\n\ndef refused(c):\n    return c in REFUSED_GIT_SUBCOMMANDS\n',
         '"push"', '"push --force"'),
        ("a regular expression", 'import re\nPATTERN = re.compile(r"^git push\\b")\n', 'r"^git push\\b"', 'r"^git (push|reset)\\b"'),
        ("a string beside a printed one on the same line", 'import re\nprint(re.sub("a", "b", "shown"))\n', '"a"', '"z"'),
        ("a string compared inside a printed argument", 'print(x == "yes")\n', '"yes"', '"no"'),
        ("a string compared inside an assignment expression in a printed argument",
         'print(allowed := command == "push")\n', '"push"', '"reset"'),
        ("a method's result compared inside a printed argument", 'print(x == "yes".upper())\n', '"yes"', '"no"'),
        ("a .format result compared inside a printed argument", 'print(x == "a {}".format(y))\n', '"a {}"', '"b {}"'),
        ("a .startswith call on a string inside a printed argument", 'print("yes".startswith(x))\n', '"yes"', '"no"'),
        ("a .count call on a string inside a printed argument", 'print("a,b".count(x))\n', '"a,b"', '"a;b"'),
        ("a join separator inside a printed argument", 'print("old, ".join(xs))\n', '"old, "', '"new, "'),
        ("a + chain join separator inside a printed argument", 'print(("old " + x).join(xs))\n', '"old "', '"new "'),
        ("the test of a conditional expression in a printed argument", 'print("a" if c == "yes" else "b")\n', '"yes"', '"no"'),
    ]
    for case_name, source, old_text, new_text in behaviour_string_cases:
        check(f"normalized AST keeps a string that carries behaviour: {case_name}",
              normalized(source) != normalized(source.replace(old_text, new_text)))
    tool_message_to_agent_string_cases = [
        ("a raised exception's message", 'def f():\n    raise ValueError("old failure")\n'),
        ("a helper printer's text", 'import sys\ndef say(stream, text):\n    print(text, file=stream)\nsay(sys.stderr, "old line")\n'),
        ("a .format template that is printed", 'print("old {}".format(1))\n'),
        ("a + chain whose other operand is a repetition", 'print("old " + ("x" * count))\n'),
        ("a keyword argument of a printing call", 'print("a", end="old")\n'),
        ("a conditional expression reached through a + parent", 'print(x + ("old" if c else "b"))\n'),
        ("a branch of a conditional expression", 'print("a" if c else "old")\n'),
        ("a method called on a method's result that is printed", 'print("old {}".format(1).strip())\n'),
    ]
    for case_name, source in tool_message_to_agent_string_cases:
        check(f"normalized AST ignores a tool-message-to-agent string: {case_name}",
              normalized(source) == normalized(source.replace("old", "new")))
    for case_name, source in (
            ("named as a message and printed", 'CHECK_MESSAGE = "old"\nprint(CHECK_MESSAGE)\n'),
            ("only printed", 'NOTE = "old"\ndef main():\n    print(NOTE)\n'),
            ("only raised", 'NOTE = "old"\ndef main():\n    raise ValueError(NOTE)\n'),
            ("assigned inside a module-level if", 'if True:\n    NOTE_MESSAGE = "old"\nprint(NOTE_MESSAGE)\n')):
        check(f"normalized AST keeps a module constant's value {case_name}",
              normalized(source) != normalized(source.replace("old", "new")))
    steering_constant_source = 'MODE = "old"\ndef main(requested_mode):\n    print(MODE)\n    if requested_mode == MODE:\n        return 1\n'
    check("normalized AST keeps a printed module constant that is also compared",
          normalized(steering_constant_source) != normalized(steering_constant_source.replace("old", "new")))
    prompt_before = "# Task\n\nRead the whole file, then\nreport each name.\n\n- first step\n- second step\n"
    compare = review_plan_module.prompt_texts_differ_only_in_trailing_whitespace_or_blank_lines
    cosmetic_cases = [
        ("trailing spaces and tabs added", prompt_before.replace("then\n", "then  \t\n").replace("step\n", "step \n"), True),
        ("extra blank lines between paragraphs", prompt_before.replace("# Task\n\n", "# Task\n\n\n\n"), True),
        ("a blank line holding only spaces", prompt_before.replace("# Task\n\n", "# Task\n   \n"), True),
        ("blank lines added at the start and the end", "\n\n" + prompt_before + "\n\n", True),
        ("an f-string with trailing spaces added, read from its source", None, True),
        ("a moved line break", prompt_before.replace("then\nreport", "then report"), False),
        ("dropped emphasis marks", prompt_before.replace("whole", "**whole**"), False),
        ("a paragraph split by a blank line", prompt_before.replace("then\nreport", "then\n\nreport"), False),
        ("a changed word", prompt_before.replace("second step", "next step"), False),
    ]
    reviewed_pairs_that_are_not_cosmetic = [
        ("Edit _private_helper only.", "Edit private_helper only."),
        ("Edit __init__.py now.", "Edit init.py now."),
        ("Write to /tmp/_scratch now.", "Write to /tmp/scratch now."),
        ("Delete files matching *.pyc here.", "Delete files matching .pyc here."),
        ("Pass **kwargs on.", "Pass kwargs on."),
        ("Wait 2 * 3 seconds.", "Wait 2 3 seconds."),
        ("Name it x _ y.", "Name it x y."),
        ("Use \\*args here.", "Use \\args here."),
        ("1. first\n2. second", "1. first\n3. second"),
        ("1. first\n2. second", "- first\n- second"),
        ("- a\n  - b", "- a\n- b"),
        ("Run `` _x `` now.", "Run `` x `` now."),
        ("Run `a  b` now.", "Run `a b` now."),
        ("Run `x now.", "Run x now."),
        ("Hello {name}", "f'Hello {name}'"),
        ("Hello", "f'Hello'"),
        ("Use {x} here.", "Use  {x}  here."),
        ("f\"Report {len('a b')}\"", "f\"Report {len('a  b')}\""),
        ("Delete every __pycache__ directory first.", "Delete every pycache directory first."),
        ("Call __init__ first.", "Call init first."),
        ("Edit __main__.", "Edit main."),
        ("f'Delete __pycache__ in {d}.'", "f'Delete pycache in {d}.'"),
        ("Remove *tmp* files.", "Remove tmp files."),
        ("Delete `build`/old now.", "Delete `build` /old now."),
        ("Run `make`test now.", "Run `make` test now."),
        ("Run x`a`.", "Run x `a`."),
        ("Text\n---", "Text ---"),
        ("Text\n===\nmore", "Text === more"),
        ("a\n> quote", "a > quote"),
        ("| a | b |\n|---|---|", "| a | b | |---|---|"),
        ("a\n\n    code  x", "a\n\n    code x"),
    ]
    check("a prompt text that is not Python source is read as plain text with no fields",
          review_plan_module.prompt_text_handed_to_agent("Read the file now.") == (False, "Read the file now.", ()))
    check("a prompt text that parses as Python but is not an f-string is read as plain text with no fields",
          review_plan_module.prompt_text_handed_to_agent("report") == (False, "report", ()))
    check("an f-string prompt is read as the text it builds, with each field's source",
          review_plan_module.prompt_text_handed_to_agent("f'Read {path}\\nnow.'")
          == (True, "Read " + review_plan_module.F_STRING_FIELD_STAND_IN.format(index=0) + "\nnow.", ("{path}",)))
    for before, after in reviewed_pairs_that_are_not_cosmetic:
        check(f"prompt comparison: {before!r} to {after!r} is not a cosmetic-change", compare(before, after) is False)
    for name, before, after in [("a trailing newline added where the old text had none", "Read the file.", "Read the file.\n"),
                                ("trailing newlines added where the old text had none", "Read the file.", "Read the file.\n\n")]:
        check(f"prompt comparison: {name} is a cosmetic-change", compare(before, after) is True, (before, after))
    for name, prompt_after, expected in cosmetic_cases:
        before, after = prompt_before, prompt_after
        if prompt_after is None:
            before, after = "f'Read {path!r}\\nthen report.'", "f'Read {path!r}  \\nthen report.'"
        check(f"prompt comparison: {name} is {'a cosmetic-change' if expected else 'not a cosmetic-change'}",
              compare(before, after) is expected, (before, after))
    check("hunk parser handles omitted counts and zero-line sides",
          review_plan_module.parse_diff_hunk_line_ranges("@@ -1 +2 @@\n-x\n+y\n@@ -3,0 +4,2 @@ context\n@@ -9,3 +8,0 @@\n")
          == [(1, 1, 2, 1), (3, 0, 4, 2), (9, 3, 8, 0)])


def run_classification_cases(fixture):
    plan = fixture.plan_for_changed_file("docs/review-note.md", BASELINE_FILE_CONTENTS["docs/review-note.md"].replace("Old prose", "New prose"))
    check("Markdown prose only gets no-reviewer-tier", plan["tier"] == "no-reviewer-tier" and plan["changed_files"][0]["class"] == "prose", plan)
    check("no reviews gives round one", plan["round"] == 1 and not plan["fix_round"] and plan["delta_only_review_applies"] is None, plan)
    check("clean merged tree is a 40-hex tree", bool(re.fullmatch(r"[0-9a-f]{40}", plan["merged_tree"]["tree"])) and not plan["merged_tree"]["conflicting_paths"], plan)
    plan = fixture.plan_for_changed_file("operative-note.md", "New prose outside docs.\n")
    check("Markdown prose outside docs also gets no-reviewer-tier", plan["tier"] == "no-reviewer-tier", plan)
    plan = fixture.plan_for_changed_file("scripts/example-program-test.py", 'EXPECTED = "new"\nassert EXPECTED\n')
    check("a changed test gets codex-review-and-head-tests-tier", plan["tier"] == "codex-review-and-head-tests-tier" and plan["changed_files"][0]["class"] == "test", plan)
    plan = fixture.plan_for_changed_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace("Old", "New").replace('"old"', '"new"'))
    check("Python tool-message-to-agent string, docstring and comment changes get codex-review-and-head-tests-tier", plan["tier"] == "codex-review-and-head-tests-tier" and "tool-message-to-agent strings" in plan["tier_decided_by"], plan)
    fenced_change = BASELINE_FILE_CONTENTS["docs/review-note.md"].replace("print('old')", "print('new')")
    plan = fixture.plan_for_changed_file("docs/review-note.md", fenced_change)
    check("fenced Markdown code changes the description does not ask to have reviewed get no-reviewer-tier",
          plan["tier"] == "no-reviewer-tier" and "does not ask for a review of its code" in plan["tier_decided_by"], plan)
    plan = fixture.plan_for_changed_file("docs/review-note.md", fenced_change,
                                         description="Fix the example.\n\n#pull_request_review_plan_markdown_file_code_codex_review_tier_request `docs/review-note.md`\n")
    check("fenced Markdown code changes the description asks to have reviewed get codex-review-and-head-tests-tier",
          plan["tier"] == "codex-review-and-head-tests-tier" and "fenced code blocks" in plan["tier_decided_by"], plan)
    plan = fixture.plan_for_changed_file("docs/review-note.md", BASELINE_FILE_CONTENTS["docs/review-note.md"].replace("Old prose", "New prose"),
                                         description="#pull_request_review_plan_markdown_file_code_codex_review_tier_request docs/review-note.md")
    check("a requested Markdown file whose change is only prose gets no-reviewer-tier",
          plan["tier"] == "no-reviewer-tier" and "only prose outside fenced code blocks" in plan["tier_decided_by"], plan)
    request = "#pull_request_review_plan_markdown_file_code_codex_review_tier_request"
    for name, description in [
            ("spelled with ./", f"{request} ./docs/review-note.md"),
            ("spelled with a doubled slash", f"{request} docs//review-note.md"),
            ("in a list item", f"- {request} `docs/review-note.md`"),
            ("after a list item that opens a fenced block", f"- ```\n  print('x')\n  ```\n\n{request} docs/review-note.md"),
            ("in a nested list item indented four spaces", f"- Tests:\n    - {request} docs/review-note.md"),
            ("directly above a --- line, which makes it a setext heading", f"{request} docs/review-note.md\n---\n"),
            ("on a line after a hard line break", f"Please review:  \n{request} docs/review-note.md")]:
        plan = fixture.plan_for_changed_file("docs/review-note.md", fenced_change, description=description)
        check(f"a request {name} is read in git's spelling and gets codex-review-and-head-tests-tier",
              plan["tier"] == "codex-review-and-head-tests-tier", plan)
    for name, description in [
            ("quoted with >", f"> {request} docs/review-note.md"),
            ("in a fenced example", f"Write it like this:\n\n```\n{request} docs/review-note.md\n```\n"),
            ("in a list item's code span", f"- `{request} docs/review-note.md`"),
            ("in a code span inside a sentence", f"Add `{request} docs/review-note.md` to ask for it."),
            ("on a continuation line of a multi-line code span", f"Write `the line\n  {request} docs/review-note.md` to ask."),
            ("on an indented continuation line of a multi-line code span naming ./",
             f"Write `the line\n    {request} ./docs/review-note.md` to ask.")]:
        plan = fixture.plan_for_changed_file("docs/review-note.md", fenced_change, description=description)
        check(f"a request line {name} only shows the line, so the file stays at no-reviewer-tier",
              plan["tier"] == "no-reviewer-tier" and "does not ask for a review of its code" in plan["tier_decided_by"], plan)
    for name, description in [
            ("in a fenced example showing <path>", f"```\n{request} <path>\n```\n"),
            ("quoted with > and naming no file", f"> {request} the example above")]:
        plan = fixture.plan_for_changed_file("docs/review-note.md", fenced_change, description=description)
        check(f"a request line {name} is not refused", plan["tier"] == "no-reviewer-tier", plan)
    for name, description, expected_text, expected_exit in [
            ("naming a Markdown file the pull request does not change", f"{request} docs/review-note.md", "does not change",
             review_plan_module.PULL_REQUEST_CONTENT_REFUSAL_EXIT_STATUS),
            ("naming a mistyped path", f"{request} docs/reveiw-other-note.md", "does not change",
             review_plan_module.PULL_REQUEST_CONTENT_REFUSAL_EXIT_STATUS),
            ("joining two paths with a comma", f"{request} docs/other-note.md,docs/review-note.md", "names no Markdown file", 1),
            ("naming a path outside the repository", f"{request} ../other-note.md", "names no Markdown file", 1)]:
        fixture.reset_fixture_to_base()
        fixture.write_fixture_file("docs/other-note.md", "```\nprint('x')\n```\n")
        fixture.configure_github_answers(fixture.commit_fixture_changes("change docs/other-note.md"), description=description)
        refused = fixture.run_review_plan()
        check(f"a request {name} is refused with exit {expected_exit} and says why",
              refused.returncode == expected_exit and expected_text in refused.stderr, (refused.returncode, refused.stdout, refused.stderr))
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("docs/review-note.md", fenced_change)
    fixture.configure_github_answers(fixture.commit_fixture_changes("change docs/review-note.md"),
                                     description="#pull_request_review_plan_markdown_file_code_codex_review_tier_request the example above")
    refused = fixture.run_review_plan()
    check("a #pull_request_review_plan_markdown_file_code_codex_review_tier_request line naming no Markdown file is refused with exit 1 and says how to write it",
          refused.returncode == 1 and "names no Markdown file" in refused.stderr
          and "#pull_request_review_plan_markdown_file_code_codex_review_tier_request <repository-relative path ending in .md>" in refused.stderr,
          (refused.returncode, refused.stdout, refused.stderr))
    full_reviewer_cases = [
        ("Python logic changes get claude-and-codex-review-and-head-tests-tier", "scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace("return 1", "return 2")),
        ("every hook directory file gets claude-and-codex-review-and-head-tests-tier", ".claude/guard-hooks/example-hook.py", 'print("new")\n'),
        ("settings gets claude-and-codex-review-and-head-tests-tier", ".claude/settings.json", '{"hooks": {}}\n'),
        ("a Bash guard string-only change gets claude-and-codex-review-and-head-tests-tier", ".claude/guard-hooks/synthetic-keystroke-guard-hook.py", 'print("new")\n'),
        ("a registered hook string-only change gets claude-and-codex-review-and-head-tests-tier", "scripts/registered-example-hook.py", 'print("new")\n'),
        ("a new Python program gets claude-and-codex-review-and-head-tests-tier", "scripts/new-example-program.py", 'print("new")\n'),
        ("a test under the hook directory gets claude-and-codex-review-and-head-tests-tier", ".claude/guard-hooks/example-hook-test.py", 'print("new")\n'),
        ("a command list element that is not printed gets claude-and-codex-review-and-head-tests-tier", "scripts/guard-example.py",
         BASELINE_FILE_CONTENTS["scripts/guard-example.py"].replace('"push"', '"push --force"')),
        ("a widened regular expression gets claude-and-codex-review-and-head-tests-tier", "scripts/pattern-example.py",
         BASELINE_FILE_CONTENTS["scripts/pattern-example.py"].replace("push", "(push|reset)")),
        ("a number constant change gets claude-and-codex-review-and-head-tests-tier", "scripts/pattern-example.py",
         BASELINE_FILE_CONTENTS["scripts/pattern-example.py"].replace("LIMIT = 1", "LIMIT = 2")),
    ]
    for case_name, path, content in full_reviewer_cases:
        plan = fixture.plan_for_changed_file(path, content)
        check(case_name, plan["tier"] == "claude-and-codex-review-and-head-tests-tier" and path in plan["tier_decided_by"], plan)
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/a-new-program.py", "VALUE = 1\n")
    fixture.write_fixture_file("scripts/registered-example-hook.py", 'print("new")\n')
    head = fixture.commit_fixture_changes("hook priority over path order")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("always-full hook wins the deciding line before path order", "scripts/registered-example-hook.py" in plan["tier_decided_by"], plan)
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file(".claude/guard-hooks/example-hook.py", 'print("new")\n')
    fixture.write_fixture_file(".claude/guard-hooks/example-hook-test.py", 'print("new")\n')
    head = fixture.commit_fixture_changes("hook program priority over hook test")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("the deciding line prefers the hook program over its earlier-sorting test",
          plan["tier"] == "claude-and-codex-review-and-head-tests-tier"
          and ".claude/guard-hooks/example-hook.py" in plan["tier_decided_by"]
          and "example-hook-test.py" not in plan["tier_decided_by"], plan)
    plan = fixture.plan_for_changed_file("scripts/example-program.py", "def broken(:\n")
    check("unparseable Python gets claude-and-codex-review-and-head-tests-tier with side named", plan["tier"] == "claude-and-codex-review-and-head-tests-tier" and "does not parse at new side" in plan["tier_decided_by"], plan)
    fixture.reset_fixture_to_base()
    (fixture.repository / "scripts/example-program.py").unlink()
    head = fixture.commit_fixture_changes("delete program")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("deleted Python gets claude-and-codex-review-and-head-tests-tier", plan["tier"] == "claude-and-codex-review-and-head-tests-tier" and "is deleted" in plan["tier_decided_by"], plan)
    fixture.reset_fixture_to_base()
    fixture.configure_github_answers(fixture.base_head)
    plan = fixture.read_review_plan()
    check("an empty change set gets no-reviewer-tier with explicit reason", plan["tier"] == "no-reviewer-tier" and plan["tier_decided_by"] == "the pull request changes no file", plan)


def run_replaces_line_cases(fixture):
    """A #replaces line adds each replaced pull request's reviewed heads to the round."""
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace("return 1", "return 2"))
    head = fixture.commit_fixture_changes("replacement")
    link = f"https://github.com/{FIXTURE_GITHUB_REPOSITORY}/pull/"
    fixture.set_github_response("pull-request-800.json", {"url": f"{link}800", "body": f"- #replaces {link}700"})
    fixture.set_github_response("pull-request-700.json", {"url": f"{link}700", "body": None})
    fixture.set_github_response("reviews-800.json", [[fixture_review(81, "1" * 40), fixture_review(82, "2" * 40)],
                                                     [fixture_review(83, "2" * 40, state="CHANGES_REQUESTED"),
                                                      fixture_review(84, "3" * 40, state="PENDING", submitted_at=None)]])
    fixture.set_github_response("reviews-700.json", [[fixture_review(71, "4" * 40)]])
    try:
        fixture.configure_github_answers(head, description=f"Text.\n#replaces {link}800\n")
        plan = fixture.read_review_plan()
        check("a #replaces chain adds each replaced pull request's reviewed heads, oldest first, to round one",
              plan["round"] == 4 and not plan["fix_round"]
              and plan["replaced_pull_requests"] == [{"number": 700, "url": f"{link}700", "reviewed_heads": 1},
                                                     {"number": 800, "url": f"{link}800", "reviewed_heads": 2}], plan)
        text = fixture.run_review_plan(json_output=False)
        check("the text plan names each replaced pull request under its round line",
              text.returncode == 0 and f"round: 4\n  carried over by #replaces: 1 reviewed heads of {link}700\n"
              f"  carried over by #replaces: 2 reviewed heads of {link}800\n" in text.stdout, text.stdout + text.stderr)
        fixture.configure_github_answers(head, description="#replaces 800")
        result = fixture.run_review_plan()
        check("a #replaces line with no full link is refused with what to write",
              content_refusal_has_expected_prefix(result) and "has the line `#replaces 800`" in result.stderr, result.stderr)
    finally:
        for name in ("pull-request-800.json", "pull-request-700.json", "reviews-800.json", "reviews-700.json"):
            (fixture.control_directory / name).unlink()


def run_fix_round_cases(fixture):
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace("return 1", "return 2"))
    earlier = fixture.commit_fixture_changes("first reviewed head")
    fixture.write_fixture_file("scripts/example-program.py", (fixture.repository / "scripts/example-program.py").read_text().replace('"old"', '"new"'))
    head = fixture.commit_fixture_changes("message fix")
    reviews = [[fixture_review(101, earlier), fixture_review(102, earlier, state="APPROVED")],
               [fixture_review(103, head, submitted_at="2026-01-02T00:00:00Z"),
                fixture_review(104, "9" * 40, state="PENDING", submitted_at=None)]]
    fixture.configure_github_answers(head, reviews=reviews,
                                     comments=[[{"pull_request_review_id": 101}, {"pull_request_review_id": 101}],
                                               [{"pull_request_review_id": 102}, {"pull_request_review_id": 104}]])
    plan = fixture.read_review_plan()
    check("a string fix gives round two and delta-only codex-review-and-head-tests-tier", plan["round"] == 2 and plan["fix_round"] and plan["delta_tier"] == "codex-review-and-head-tests-tier" and plan["delta_only_review_applies"] and plan["delta_range"] == f"{earlier}..{head}", plan)
    check("inline comments are counted per review across pages", [review["inline_comments"] for review in plan["reviews"]] == [2, 1, 0], plan["reviews"])
    check("pending reviews are ignored and current-head reviews do not raise the round", len(plan["reviews"]) == 3 and plan["round"] == 2 and plan["reviews"][-1]["head_relation"] == "current head", plan)
    fixture.write_fixture_file("scripts/example-program.py", (fixture.repository / "scripts/example-program.py").read_text().replace("return 2", "return 3"))
    logic_head = fixture.commit_fixture_changes("logic fix")
    fixture.configure_github_answers(logic_head, reviews=[[fixture_review(101, earlier)]])
    plan = fixture.read_review_plan()
    check("a program logic delta keeps delta-only review at the claude-and-codex-review-and-head-tests-tier delta tier",
          plan["delta_only_review_applies"] is True and plan["delta_only_review_reasons"] == []
          and [entry["path"] for entry in plan["delta_files"]] == ["scripts/example-program.py"]
          and plan["delta_tier"] == "claude-and-codex-review-and-head-tests-tier"
          and "scripts/example-program.py" in plan["delta_tier_decided_by"], plan)
    fixture.configure_github_answers(logic_head, reviews=[[fixture_review(101, "a" * 40)]])
    plan = fixture.read_review_plan()
    check("an unavailable earlier head voids delta-only review without a delta tier", plan["delta_tier"] is None and not plan["delta_only_review_applies"] and "not in this repository" in plan["delta_only_review_reasons"][0], plan)
    fixture.configure_github_answers(logic_head, reviews=[[fixture_review(102, earlier, submitted_at="2026-01-03T00:00:00Z"),
                                                           fixture_review(101, head), fixture_review(103, logic_head)]])
    plan = fixture.read_review_plan()
    check("rounds count distinct earlier heads and select the latest submitted review", plan["round"] == 3 and plan["earlier_reviewed_head"] == earlier, plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"reviewed"'))
    earlier = fixture.commit_fixture_changes("review before main merge")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("scripts/unrelated-main-program.py", 'MAIN_VALUE = 1\nprint("main-only message")\n')
    main_head = fixture.commit_fixture_changes("unrelated main change")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)
    fixture.git_command("checkout", "-q", "--detach", earlier)
    fixture.git_command("merge", "-q", "--no-ff", "-m", "merge main", main_head)
    merge_head = fixture.git_command("rev-parse", "HEAD")
    fixture.write_fixture_file("scripts/example-program.py", (fixture.repository / "scripts/example-program.py").read_text().replace('"reviewed"', '"fixed"'))
    head = fixture.commit_fixture_changes("fix after main merge")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], live_base=main_head)
    plan = fixture.read_review_plan()
    check("a main merge voids delta-only review and names its short hash", not plan["delta_only_review_applies"] and any(merge_head[:12] in reason for reason in plan["delta_only_review_reasons"]), plan)
    check("a main merge restricts delta files to the pull request's own files", plan["delta_files_restricted_to_pull_request_files"] and [entry["path"] for entry in plan["delta_files"]] == ["scripts/example-program.py"] and plan["delta_tier"] == "codex-review-and-head-tests-tier", plan)
    check("a main merge excludes main-only files and messages from delta tool-message-to-agent text",
          not any(entry["path"] == "scripts/unrelated-main-program.py"
                  or "main-only message" in (entry["old_text"] or "")
                  or "main-only message" in (entry["new_text"] or "")
                  for entry in plan["tool_message_to_agent_text_delta"]), plan["tool_message_to_agent_text_delta"])
    skeleton_result = fixture.run_review_plan("--brief-skeleton", str(fixture.control_directory / "fix-round-brief.md"))
    skeleton_text = (fixture.control_directory / "fix-round-brief.md").read_text()
    check("a fix round brief includes delta tier, restrictions and every verdict reason", skeleton_result.returncode == 0 and "delta tier: codex-review-and-head-tests-tier" in skeleton_text and "files restricted" in skeleton_text and merge_head[:12] in skeleton_text, skeleton_text)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("docs/main-side-note.txt", "Main side history.\n")
    main_side_line_head = fixture.commit_fixture_changes("main side line before main merge")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("docs/plain-note.txt", "Main first-parent history.\n")
    fixture.commit_fixture_changes("main first parent before main merge")
    fixture.git_command("merge", "-q", "--no-ff", "-m", "main merges side line", main_side_line_head)
    main_merge_commit_head = fixture.git_command("rev-parse", "HEAD")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_merge_commit_head)
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"reviewed"'))
    branch_reviewed_commit_head = fixture.commit_fixture_changes("reviewed branch before main with merge history")
    fixture.git_command("merge", "-q", "--no-ff", "-m", "branch merges main with merge history", main_merge_commit_head)
    branch_merge_commit_head = fixture.git_command("rev-parse", "HEAD")
    fixture.write_fixture_file("scripts/example-program.py", (fixture.repository / "scripts/example-program.py").read_text().replace('"reviewed"', '"fixed"'))
    branch_fixed_commit_head = fixture.commit_fixture_changes("string fix after branch merges main")
    fixture.configure_github_answers(branch_fixed_commit_head,
                                     reviews=[[fixture_review(101, branch_reviewed_commit_head)]],
                                     live_base=main_merge_commit_head)
    plan = fixture.read_review_plan()
    expected_merge_commit_reason = "the delta holds merge commit(s): " + branch_merge_commit_head[:12]
    check("delta merge reasons name only the branch merge and exclude main's own merge",
          plan["delta_only_review_reasons"] == [expected_merge_commit_reason]
          and main_merge_commit_head[:12] not in plan["delta_only_review_reasons"][0], plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"earlier"'))
    earlier = fixture.commit_fixture_changes("old branch history")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"rewritten"'))
    head = fixture.commit_fixture_changes("rewritten branch history")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    plan = fixture.read_review_plan()
    check("rewritten history voids delta-only review", not plan["delta_only_review_applies"] and "the branch's history was rewritten" in plan["delta_only_review_reasons"], plan)
    check("rewritten history also restricts the delta's files", plan["delta_files_restricted_to_pull_request_files"], plan)


def run_bash_guard_hooks_dispatcher_guard_list_cases(fixture):
    dispatcher_path = ".claude/guard-hooks/bash-guard-hooks-dispatcher.py"
    list_path = ".claude/guard-hooks/bash-guard-hooks-dispatcher-guard-list.json"
    dispatcher_settings = json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"command": f'python3 "$CLAUDE_PROJECT_DIR"/{dispatcher_path}'}]}]}}) + "\n"

    def dispatcher_base(guard_list):
        fixture.reset_fixture_to_base()
        fixture.write_fixture_file(".claude/settings.json", dispatcher_settings)
        if isinstance(guard_list, bytes):
            (fixture.repository / list_path).write_bytes(guard_list)
        elif guard_list is not None:
            fixture.write_fixture_file(list_path, guard_list)
        head = fixture.commit_fixture_changes("main runs the dispatcher")
        fixture.git_command("update-ref", "refs/remotes/origin/main", head)
        return head

    main_head = dispatcher_base(json.dumps(
        {"guards": [{"path": "scripts/sibling-program.py", "timeout_seconds": 30}]}) + "\n")
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("branch message")\n')
    fixture.configure_github_answers(fixture.commit_fixture_changes("branch changes a listed guard"),
                                     live_base=main_head)
    plan = fixture.read_review_plan()
    entry = next(entry for entry in plan["changed_files"] if entry["path"] == "scripts/sibling-program.py")
    check("a guard named only in the Bash guard hooks dispatcher's guard list, outside .claude/guard-hooks/, is a "
          "claude-and-codex-review-and-head-tests-tier hook",
          entry["class"] == "hook" and entry["tier"] == "claude-and-codex-review-and-head-tests-tier", plan)

    for name, guard_list, expected in (
            ("missing", None, "that revision has no such file"),
            ("not JSON", "not JSON\n", "cannot be read"),
            ("without a timeout", '{"guards": [{"path": "scripts/sibling-program.py"}]}\n', "holds the entry")):
        main_head = dispatcher_base(guard_list)
        fixture.write_fixture_file("scripts/sibling-program.py", 'print("branch message")\n')
        fixture.configure_github_answers(fixture.commit_fixture_changes("branch"), live_base=main_head)
        result = fixture.run_review_plan()
        check(f"main's guard list is {name}: a refusal names the list and the revision, and sends it to "
              "agent-controls-master only",
              result.returncode == 1 and list_path in result.stderr and main_head in result.stderr
              and expected in result.stderr and "Traceback" not in result.stderr
              and "Send agent-controls-master, which owns the Bash guards, an agent message holding this whole "
                  "message." in result.stderr.splitlines()
              and "author" not in result.stderr and "run `" in result.stderr,
              (result.returncode, result.stdout[-300:], result.stderr[-1500:]))

    main_head = dispatcher_base(json.dumps(
        {"guards": [{"path": "scripts/sibling-program.py", "timeout_seconds": 30}]}) + "\n")
    fixture.write_fixture_file(list_path, '{"guards": [{"path": "scripts/sibling-program.py"}]}\n')
    head = fixture.commit_fixture_changes("branch drops a guard's timeout")
    fixture.configure_github_answers(head, live_base=main_head)
    result = fixture.run_review_plan()
    check("only the head's guard list is unreadable: the refusal names the head and sends it to the pull request's "
          "author only",
          result.returncode == 1 and head in result.stderr and "holds the entry" in result.stderr
          and "Send the pull request's author an agent message holding this whole message; the author fixes that "
              "file, or merges main on the pull request's branch." in result.stderr.splitlines()
          and "agent-controls-master" not in result.stderr and "Traceback" not in result.stderr,
          (result.returncode, result.stdout[-300:], result.stderr[-1500:]))

    main_head = dispatcher_base(b'{"guards": [{"path": "scripts/sib\xffling.py", "timeout_seconds": 30}]}\n')
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("branch message")\n')
    fixture.configure_github_answers(fixture.commit_fixture_changes("branch"), live_base=main_head)
    result = fixture.run_review_plan()
    check("a guard list holding a byte that is not UTF-8 is refused, as the dispatcher refuses the file on disk",
          result.returncode == 1 and list_path in result.stderr and "cannot be read" in result.stderr
          and "Traceback" not in result.stderr, (result.returncode, result.stdout[-300:], result.stderr[-1500:]))

    readable_guard_list = json.dumps({"guards": [{"path": "scripts/sibling-program.py", "timeout_seconds": 30}]}) + "\n"
    main_head = dispatcher_base(readable_guard_list)
    fixture.write_fixture_file(list_path, '{"guards": [{"path": "scripts/sibling-program.py"}]}\n')
    earlier = fixture.commit_fixture_changes("branch drops a guard's timeout, and that head is reviewed")
    fixture.write_fixture_file(list_path, readable_guard_list)
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("branch message")\n')
    head = fixture.commit_fixture_changes("branch restores the timeout")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], live_base=main_head)
    result = fixture.run_review_plan()
    plan = fixture.read_review_plan() if result.returncode == 0 else None
    check("only the earlier reviewed head's guard list is unreadable: the whole pull request is planned for review, "
          "and the reason names the list's problem and that head",
          plan is not None and plan["delta_only_review_applies"] is False and plan["delta_files"] == []
          and plan["delta_tier"] is None and len(plan["delta_only_review_reasons"]) == 1
          and earlier in plan["delta_only_review_reasons"][0]
          and "holds the entry" in plan["delta_only_review_reasons"][0],
          plan or (result.returncode, result.stderr[-1500:]))

    unreadable_guard_list = '{"guards": [{"path": "scripts/sibling-program.py"}]}\n'
    main_head = dispatcher_base(readable_guard_list)
    fixture.write_fixture_file(list_path, unreadable_guard_list)
    earlier = fixture.commit_fixture_changes("branch drops a guard's timeout, and that head is reviewed")
    fixture.git_command("checkout", "-q", "--detach", main_head)
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("rewritten branch message")\n')
    head = fixture.commit_fixture_changes("branch rewritten from main")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], live_base=main_head)
    result = fixture.run_review_plan()
    plan = fixture.read_review_plan() if result.returncode == 0 else None
    check("a rewritten history and an unreadable earlier reviewed head's guard list: every reason is listed",
          plan is not None and plan["delta_only_review_applies"] is False
          and "the branch's history was rewritten" in plan["delta_only_review_reasons"]
          and any(earlier in reason and "holds the entry" in reason for reason in plan["delta_only_review_reasons"]),
          plan or (result.returncode, result.stderr[-1500:]))

    broken_base = dispatcher_base(unreadable_guard_list)
    fixture.write_fixture_file(list_path, readable_guard_list)
    earlier = fixture.commit_fixture_changes("branch fixes the guard list, and that head is reviewed")
    fixture.git_command("checkout", "-q", "--detach", broken_base)
    fixture.write_fixture_file(list_path, readable_guard_list)
    main_head = fixture.commit_fixture_changes("main fixes the guard list")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("rewritten branch message")\n')
    head = fixture.commit_fixture_changes("branch rewritten from main")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], live_base=main_head)
    result = fixture.run_review_plan()
    plan = fixture.read_review_plan() if result.returncode == 0 else None
    guard_reasons = [reason for reason in (plan or {}).get("delta_only_review_reasons", []) if "guard list" in reason]
    check("only the earlier merge base's guard list is unreadable: the reason names that revision, not the earlier "
          "reviewed head",
          len(guard_reasons) == 1 and broken_base in guard_reasons[0] and earlier not in guard_reasons[0],
          plan or (result.returncode, result.stderr[-1500:]))

    real_reader = review_plan_module.bash_guard_hooks_dispatcher_guard_paths_or_problem_at_revision

    def reader_failing_on_origin_main(repository, revision):
        if revision == "refs/remotes/origin/main":
            raise review_plan_module.ReviewPlanRefusal("injected git failure reading origin/main's guard-list blob")
        return None, "injected unreadable list"

    review_plan_module.bash_guard_hooks_dispatcher_guard_paths_or_problem_at_revision = reader_failing_on_origin_main
    try:
        try:
            review_plan_module.bash_guard_hooks_dispatcher_guard_paths_at_revision(fixture.repository, "f" * 40)
            raised = None
        except review_plan_module.ReviewPlanRefusal as error:
            raised = error
        message = (review_plan_module.pull_request_review_plan_refusal_message_for_unreadable_bash_guard_hooks_dispatcher_guard_list(
            raised, "python3 scripts/pull-request-review-plan.py --pull-request 1")
            if isinstance(raised, review_plan_module.BashGuardHooksDispatcherGuardListUnreadableAtRevision) else "")
    finally:
        review_plan_module.bash_guard_hooks_dispatcher_guard_paths_or_problem_at_revision = real_reader
    check("an unreadable guard list raises its typed refusal without reading origin/main, so a failing read there "
          "cannot stop the whole-pull-request fallback; the planner's refusal then names that failure",
          isinstance(raised, review_plan_module.BashGuardHooksDispatcherGuardListUnreadableAtRevision)
          and "injected git failure" in message and "agent-controls-master" in message,
          (type(raised).__name__, str(raised), message))

    merge_queue_program = REVIEW_PLAN_SCRIPT.with_name(
        "merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py")
    main_head = dispatcher_base(unreadable_guard_list)
    importer = subprocess.run(
        [sys.executable, "-B", "-c", (
            "import importlib.util, sys\n"
            "sys.argv = [sys.argv[1], 'merge-batch-run-in-queue-order']\n"
            "spec = importlib.util.spec_from_file_location('merge_queue', sys.argv[0])\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n"
            "try:\n"
            "    module.review_plan.bash_guard_hooks_dispatcher_guard_paths_at_revision(sys.argv_repository, sys.argv_revision)\n"
            "except module.review_plan.ReviewPlanRefusal as error:\n"
            "    print(error)\n").replace("sys.argv_repository", repr(str(fixture.repository)))
         .replace("sys.argv_revision", repr(main_head)), str(merge_queue_program)],
        capture_output=True, text=True, timeout=FIXTURE_SUBPROCESS_TIMEOUT_SECONDS)
    rerun_lines = [line for line in importer.stdout.splitlines() if "run `" in line]
    check("the refusal raised through the merge queue program's import names the planner, not the merge batch, "
          "as the command to run",
          importer.returncode == 0 and len(rerun_lines) == 1 and str(REVIEW_PLAN_SCRIPT) in rerun_lines[0]
          and "merge-batch" not in importer.stdout and main_head in importer.stdout,
          (importer.returncode, importer.stdout[-1500:], importer.stderr[-1500:]))


def run_hook_registration_and_delta_boundary_cases(fixture):
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file(".claude/settings.json", '{"hooks": {}}\n')
    fixture.write_fixture_file("scripts/registered-example-hook.py", 'print("branch message")\n')
    branch_removed_hook_head = fixture.commit_fixture_changes("branch removes registration and changes hook string")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file(".claude/settings.json", '{"hooks": {}}\n')
    main_removed_hook_head = fixture.commit_fixture_changes("main removes hook registration")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_removed_hook_head)
    fixture.configure_github_answers(branch_removed_hook_head, live_base=main_removed_hook_head)
    plan = fixture.read_review_plan()
    merge_base_hook_entry = next(entry for entry in plan["changed_files"]
                                if entry["path"] == "scripts/registered-example-hook.py")
    check("a registration present only at the merge base keeps the program a claude-and-codex-review-and-head-tests-tier hook",
          merge_base_hook_entry["class"] == "hook" and merge_base_hook_entry["tier"] == "claude-and-codex-review-and-head-tests-tier", plan)

    run_bash_guard_hooks_dispatcher_guard_list_cases(fixture)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("branch message")\n')
    head = fixture.commit_fixture_changes("branch before main hook registration")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    sibling_hook_settings = json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"command": "python3 $CLAUDE_PROJECT_DIR/scripts/sibling-program.py"}]}]}}) + "\n"
    fixture.write_fixture_file(".claude/settings.json", sibling_hook_settings)
    main_head = fixture.commit_fixture_changes("main registers branch program as hook")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)
    fixture.configure_github_answers(head, live_base=main_head)
    plan = fixture.read_review_plan()
    check("whole PR hook registrations come from the diff base rather than the merge base",
          plan["tier"] == "claude-and-codex-review-and-head-tests-tier" and plan["changed_files"][0]["class"] == "hook"
          and plan["merge_base"] != main_head, plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("reviewed message")\n')
    delta_hook_earlier_head = fixture.commit_fixture_changes("reviewed head before main hook registration")
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("fixed message")\n')
    delta_hook_changed_head = fixture.commit_fixture_changes("string fix before main hook registration")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file(".claude/settings.json", sibling_hook_settings)
    delta_hook_main_head = fixture.commit_fixture_changes("main registers program after branch was cut")
    fixture.git_command("update-ref", "refs/remotes/origin/main", delta_hook_main_head)
    fixture.configure_github_answers(delta_hook_changed_head,
                                     reviews=[[fixture_review(101, delta_hook_earlier_head)]],
                                     live_base=delta_hook_main_head)
    plan = fixture.read_review_plan()
    delta_hook_program_entry = next(entry for entry in plan["delta_files"]
                                   if entry["path"] == "scripts/sibling-program.py")
    check("delta hook registrations include the diff base when main registers the program after the branch was cut",
          delta_hook_program_entry["class"] == "hook" and delta_hook_program_entry["tier"] == "claude-and-codex-review-and-head-tests-tier"
          and plan["delta_tier"] == "claude-and-codex-review-and-head-tests-tier" and plan["delta_only_review_applies"] is True, plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file(".claude/settings.json", sibling_hook_settings)
    earlier = fixture.commit_fixture_changes("earlier round registers hook")
    fixture.write_fixture_file(".claude/settings.json", BASELINE_FILE_CONTENTS[".claude/settings.json"])
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("changed after registration")\n')
    head = fixture.commit_fixture_changes("remove registration and change old hook")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    plan = fixture.read_review_plan()
    delta_entry = next(entry for entry in plan["delta_files"] if entry["path"] == "scripts/sibling-program.py")
    check("delta hook registrations include the earlier reviewed head even after removal",
          delta_entry["class"] == "hook" and delta_entry["tier"] == "claude-and-codex-review-and-head-tests-tier"
          and plan["changed_files"][0]["class"] == "code", plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"earlier"'))
    earlier = fixture.commit_fixture_changes("earlier head before rewrite and merge")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("docs/plain-note.txt", "Main's unrelated prose.\n")
    main_head = fixture.commit_fixture_changes("main before rewritten branch merge")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace("return 1", "return 4"))
    fixture.commit_fixture_changes("rewritten logic")
    fixture.git_command("merge", "-q", "--no-ff", "-m", "merge after rewrite", main_head)
    head = fixture.git_command("rev-parse", "HEAD")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], live_base=main_head)
    plan = fixture.read_review_plan()
    check("a claude-and-codex-review-and-head-tests-tier program delta after a merge and rewritten history lists only those two reasons",
          plan["delta_only_review_applies"] is False and plan["delta_tier"] == "claude-and-codex-review-and-head-tests-tier"
          and len(plan["delta_only_review_reasons"]) == 2
          and head[:12] in plan["delta_only_review_reasons"][0]
          and "history was rewritten" in plan["delta_only_review_reasons"][1], plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"earlier"'))
    fixture.write_fixture_file("docs/plain-note.txt", "Earlier round's own prose.\n")
    earlier = fixture.commit_fixture_changes("earlier changes later reverted")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("scripts/unrelated-main-program.py", "VALUE = 1\n")
    main_head = fixture.commit_fixture_changes("unrelated main before revert")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)
    fixture.git_command("checkout", "-q", "--detach", earlier)
    fixture.git_command("merge", "-q", "--no-ff", "-m", "merge before reverting own file", main_head)
    fixture.write_fixture_file("docs/plain-note.txt", BASELINE_FILE_CONTENTS["docs/plain-note.txt"])
    head = fixture.commit_fixture_changes("revert earlier prose")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], live_base=main_head)
    plan = fixture.read_review_plan()
    check("restricted delta retains files belonging only to the earlier PR diff",
          [entry["path"] for entry in plan["delta_files"]] == ["docs/plain-note.txt"]
          and plan["delta_tier"] == "no-reviewer-tier", plan)

    fixture.reset_fixture_to_base()
    fixture.git_command("mv", "scripts/sibling-program.py", "scripts/renamed-sibling-program.py")
    head = fixture.commit_fixture_changes("program rename")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("program renames are deletion plus addition and get claude-and-codex-review-and-head-tests-tier",
          sorted(entry["status"] for entry in plan["changed_files"]) == ["A", "D"]
          and plan["tier"] == "claude-and-codex-review-and-head-tests-tier", plan)


def run_agent_text_cases(fixture):
    fixture.reset_fixture_to_base()
    long_help_program_source = '"""' + "\n".join(f"Help line {line_number}." for line_number in range(1, 13)) + '\n"""\nHELP_TEXT = __doc__\n'
    fixture.write_fixture_file("scripts/long-help-program.py", long_help_program_source)
    long_help_merge_base_head = fixture.commit_fixture_changes("long help program at merge base")
    fixture.git_command("update-ref", "refs/remotes/origin/main", long_help_merge_base_head)
    fixture.write_fixture_file("scripts/long-help-program.py", long_help_program_source.replace("Help line 6.", "Help line six."))
    long_help_changed_head = fixture.commit_fixture_changes("change one long help docstring line")
    fixture.configure_github_answers(long_help_changed_head, live_base=long_help_merge_base_head)
    long_help_text_result = fixture.run_review_plan(json_output=False)
    unchanged_help_docstring_lines = [f"Help line {line_number}." for line_number in range(1, 13) if line_number != 6]
    check("long tool-message-to-agent text shows changed lines without repeating unchanged docstring lines",
          long_help_text_result.returncode == 0 and "changed lines:" in long_help_text_result.stdout
          and any(line.endswith("-Help line 6.") for line in long_help_text_result.stdout.splitlines())
          and any(line.endswith("+Help line six.") for line in long_help_text_result.stdout.splitlines())
          and all(long_help_text_result.stdout.count(line) <= 1 for line in unchanged_help_docstring_lines),
          long_help_text_result)
    long_help_skeleton_path = fixture.control_directory / "long-help-review-brief.md"
    long_help_skeleton_result = fixture.run_review_plan("--brief-skeleton", str(long_help_skeleton_path))
    long_help_skeleton_text = long_help_skeleton_path.read_text()
    check("long tool-message-to-agent text skeleton uses a diff fence for changed lines",
          long_help_skeleton_result.returncode == 0
          and bool(re.search(r"^`{3,}diff$", long_help_skeleton_text, re.MULTILINE)), long_help_skeleton_text)
    long_help_json_plan = fixture.read_review_plan()
    long_help_docstring_entry = next(entry for entry in long_help_json_plan["tool_message_to_agent_text_whole_pull_request"]
                                    if entry["path"] == "scripts/long-help-program.py")
    check("long tool-message-to-agent text JSON retains full old and new docstrings",
          "Help line 6." in long_help_docstring_entry["old_text"]
          and "Help line 12." in long_help_docstring_entry["old_text"]
          and "Help line six." in long_help_docstring_entry["new_text"]
          and "Help line 12." in long_help_docstring_entry["new_text"], long_help_docstring_entry)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/agent-messages.py", BASELINE_FILE_CONTENTS["scripts/agent-messages.py"].replace("Old", "New"))
    fixture.write_fixture_file("scripts/agent-messages-test.py", 'print("New test message")\n')
    head = fixture.commit_fixture_changes("tool-message-to-agent changes")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, fixture.base_head)]])
    plan = fixture.read_review_plan()
    entries = plan["tool_message_to_agent_text_whole_pull_request"]
    f_string_entry = next((entry for entry in entries if entry["label"] == "print in show_message()"), {})
    check("changed print f-strings retain placeholders and old/new text", "{name}" in f_string_entry.get("old_text", "") and "{name}" in f_string_entry.get("new_text", "") and "Old message" in f_string_entry["old_text"] and "New message" in f_string_entry["new_text"], entries)
    f_string_command = f_string_entry.get("fast_read_command")
    f_string_target = Path(shlex.split(f_string_command)[3]) if f_string_command else Path()
    check("an f-string message's target holds the text the agent reads, each field a <filled in: source> stand-in, "
          "not the f-string's Python source",
          f_string_entry.get("new_text") == "f'New message for {name}'"
          and f_string_entry.get("new_text_as_agent_reads_it_with_placeholder_stand_ins") == "New message for <filled in: name>"
          and f_string_target.is_file() and f_string_target.read_text(encoding="utf-8") == "New message for <filled in: name>\n"
          and f_string_target.name == f_string_entry["fast_read_target_file_name"], f_string_entry)
    check("changed raise text is listed with context", any(entry["label"] == "raise in show_message()" and entry["old_text"] == "Old failure" and entry["new_text"] == "New failure" for entry in entries), entries)
    check("changed advice constants are listed", any(entry["label"] == "CHECK_ADVICE =" and entry["old_text"] == "Old advice ``` marker" and entry["new_text"] == "New advice ``` marker" for entry in entries), entries)
    check("module docstrings printed through __doc__ are listed", any(entry["label"] == "module docstring (printed by --help)" and "Old help" in entry["old_text"] and "New help" in entry["new_text"] for entry in entries), entries)
    check("unchanged strings inside a changed hunk are omitted", not any(entry["new_text"] == "unchanged" for entry in entries), entries)
    check("test strings are not tool-message-to-agent text", not any(entry["path"].endswith(("-test.py", "__test.py")) for entry in entries), entries)
    check("fix round delta also lists tool-message-to-agent strings", plan["tool_message_to_agent_text_delta"] == entries, plan)
    skeleton_path = fixture.control_directory / "agent-text-brief.md"
    result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path))
    skeleton = skeleton_path.read_text()
    check("agent text skeleton uses fences longer than embedded backticks", result.returncode == 0 and "````\nNew advice ``` marker\n````" in skeleton, skeleton)
    source_before = 'def outer():\n    class Inner:\n        def show(self):\n            sys.stderr.write("old stderr")\n            sys.stdout.write("old stdout")\n            EXTRA_MESSAGE: str = "old annotated"\n            EXTRA_MESSAGE += "old augmented"\n'
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/scoped-messages.py", source_before)
    earlier = fixture.commit_fixture_changes("scoped messages")
    fixture.write_fixture_file("scripts/scoped-messages.py", source_before.replace("old", "new"))
    head = fixture.commit_fixture_changes("scoped message changes")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    delta = fixture.read_review_plan()["tool_message_to_agent_text_delta"]
    check("stream writes and annotated/augmented assignments retain qualified contexts", {entry["label"] for entry in delta} == {"sys.stderr.write in outer.Inner.show()", "sys.stdout.write in outer.Inner.show()", "EXTRA_MESSAGE = in outer.Inner.show()"} and len(delta) == 4, delta)
    old_source = 'print(\n    "same moved message")\n'
    new_source = 'print("same moved message")\n'
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/scoped-messages.py", old_source)
    earlier = fixture.commit_fixture_changes("multiline message")
    fixture.write_fixture_file("scripts/scoped-messages.py", new_source)
    head = fixture.commit_fixture_changes("reflow message")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    plan = fixture.read_review_plan()
    check("reflowed identical messages are omitted", plan["tool_message_to_agent_text_delta"] == [], plan)
    # The collector builds each side's placeholder tuple separately, so equal tuples are distinct objects.
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/scoped-messages.py", 'print(\n    f"same moved message for {name}")\n')
    earlier = fixture.commit_fixture_changes("multiline f-string message")
    fixture.write_fixture_file("scripts/scoped-messages.py", 'print(f"same moved message for {name}")\n')
    head = fixture.commit_fixture_changes("reflow f-string message")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    plan = fixture.read_review_plan()
    check("reflowed identical f-string messages with equal placeholders are omitted",
          plan["tool_message_to_agent_text_delta"] == [], plan)
    # Modelled on pull request 2119, which changed only the recovery note that
    # IgnitionPlanWithoutConversationTail.compose() builds in a local name and returns in its prompt.
    compose_before = ('class IgnitionPlan:\n    def compose(self):\n        if self.transcript_path is None:\n'
                      '            recovery_note = "old note, whole context."\n        else:\n'
                      '            recovery_note = f"old note, transcript at {self.transcript_path}."\n'
                      '        prompt = f"{self.next_step} (Recovered: {recovery_note})"\n        return prompt\n')
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("nn-systems/handoff/recovery-note-program.py", compose_before)
    earlier = fixture.commit_fixture_changes("recovery note")
    fixture.write_fixture_file("nn-systems/handoff/recovery-note-program.py",
                               compose_before.replace("old note, transcript", "new note, transcript"))
    head = fixture.commit_fixture_changes("recovery note changed")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    delta = fixture.read_review_plan()["tool_message_to_agent_text_delta"]
    check("a changed recovery note built in a local name and returned in a prompt is listed, needing approval",
          [(entry["label"], entry["old_text"], entry["new_text"], entry["needs_user_approval"]) for entry in delta]
          == [("recovery_note = in IgnitionPlan.compose()", "f'old note, transcript at {self.transcript_path}.'",
               "f'new note, transcript at {self.transcript_path}.'", True)], delta)
    text_plan = fixture.run_review_plan(json_output=False).stdout
    check("the text plan marks the changed prompt as needing the user's approval",
          review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE in text_plan, text_plan)
    skeleton_path = fixture.control_directory / "prompt-brief.md"
    skeleton_result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path))
    skeleton = skeleton_path.read_text() if skeleton_path.exists() else ""
    check("the brief skeleton marks the changed prompt as needing the user's approval",
          skeleton_result.returncode == 0
          and review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE in skeleton,
          (skeleton_result, skeleton))
    prompt_program_before = ('def compose(path):\n    prompt = f"# Task\\n\\nRead the **whole** file {path},\\nthen report.'
                             '\\n\\n```sh\\nls  -l\\n```\\n"\n    return prompt\n')
    literal_brace_prompt = 'def compose(path):\n    prompt = "Read {path}.\\n"\n    return prompt\n'
    field_in_chain_prompt = 'def compose(path):\n    prompt = "Read " + f"{path}.  \\n"\n    return prompt\n'
    literal_chain_prompt = 'def compose(path):\n    prompt = "Read " + "the file.\\n"\n    return prompt\n'
    name_in_chain_prompt = 'def compose(path):\n    prompt = "Read " + path + ".\\n"\n    return prompt\n'
    for case_index, (name, program_before, prompt_program_after, expected_cosmetic) in enumerate([
            ("a prompt whose only change is trailing spaces", prompt_program_before, prompt_program_before.replace(",\\nthen", ",  \\nthen"), True),
            ("a prompt whose only change is an extra blank line", prompt_program_before, prompt_program_before.replace("# Task\\n\\n", "# Task\\n\\n\\n"), True),
            ("a prompt whose only change is dropped bold marks", prompt_program_before, prompt_program_before.replace("**whole**", "whole"), False),
            ("a prompt with a changed word", prompt_program_before, prompt_program_before.replace("then report", "then summarize"), False),
            ("a prompt with a changed code block", prompt_program_before, prompt_program_before.replace("ls  -l", "ls -la"), False),
            ("a literal {path} that becomes an f-string field in a + chain", literal_brace_prompt, field_in_chain_prompt, False),
            ("an f-string field in a + chain that becomes a literal {path}", field_in_chain_prompt, literal_brace_prompt, False),
            ("a literal {path} that becomes a field, the flattened texts equal",
             literal_brace_prompt, field_in_chain_prompt.replace(".  \\n", ".\\n"), False),
            ("a + chain of plain literals whose only change is trailing spaces",
             literal_chain_prompt, literal_chain_prompt.replace("file.\\n", "file.  \\n"), True),
            ("a literal {path} that becomes a name operand in a + chain", literal_brace_prompt, name_in_chain_prompt, False),
            ("a name operand in a + chain that becomes a literal {path}", name_in_chain_prompt, literal_brace_prompt, False)]):
        fixture.reset_fixture_to_base()
        fixture.write_fixture_file("nn-systems/handoff/cosmetic-prompt-program.py", program_before)
        earlier = fixture.commit_fixture_changes("prompt before")
        # On the merge base too, so that the whole pull request's list pairs the prompt with its old text.
        fixture.git_command("update-ref", "refs/remotes/origin/main", earlier)
        fixture.write_fixture_file("nn-systems/handoff/cosmetic-prompt-program.py", prompt_program_after)
        head = fixture.commit_fixture_changes("prompt after")
        fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
        delta = fixture.read_review_plan()["tool_message_to_agent_text_delta"]
        text_plan = fixture.run_review_plan(json_output=False).stdout
        skeleton_path = fixture.control_directory / f"cosmetic-prompt-brief-{case_index}.md"
        skeleton_result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path))
        skeleton = skeleton_path.read_text() if skeleton_path.exists() else ""
        expected_label, other_label = (
            (review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_WITH_COSMETIC_CHANGE_NEEDING_NO_APPROVAL_LINE,
             review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE)
            if expected_cosmetic else
            (review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE,
             review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_WITH_COSMETIC_CHANGE_NEEDING_NO_APPROVAL_LINE))
        check(f"{name} gets the {'cosmetic-change' if expected_cosmetic else 'needs-approval'} label in --json, the text plan and the brief skeleton",
              [(entry["label"], entry["needs_user_approval"], entry["cosmetic_change_needs_no_approval"]) for entry in delta]
              == [("prompt = in compose()", not expected_cosmetic, expected_cosmetic)]
              and expected_label in text_plan and other_label not in text_plan
              and skeleton_result.returncode == 0
              and expected_label in skeleton and other_label not in skeleton, (delta, text_plan, skeleton_result, skeleton))
    fixture.reset_fixture_to_base()
    printed_before = compose_before.replace("return prompt", "print(prompt)").replace("prompt", "line")
    fixture.write_fixture_file("nn-systems/handoff/recovery-note-program.py", printed_before)
    earlier = fixture.commit_fixture_changes("printed note")
    fixture.write_fixture_file("nn-systems/handoff/recovery-note-program.py",
                               printed_before.replace("old note, transcript", "new note, transcript"))
    head = fixture.commit_fixture_changes("printed note changed")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    delta = fixture.read_review_plan()["tool_message_to_agent_text_delta"]
    text_plan = fixture.run_review_plan(json_output=False).stdout
    check("a changed message built in a local name and printed is listed with no approval needed",
          [(entry["label"], entry["needs_user_approval"]) for entry in delta]
          == [("recovery_note = in IgnitionPlan.compose()", False)]
          and review_plan_module.PULL_REQUEST_REVIEW_PLAN_LABEL_PRINTED_BESIDE_CHANGED_AGENT_PROMPT_NEEDING_USER_APPROVAL_LINE not in text_plan, (delta, text_plan))
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("nn-systems/handoff/added-prompt-program.py",
                               'def compose(next_step):\n    prompt = f"added prompt: {next_step}"\n    return prompt\n\n\n'
                               'def report(name):\n    line = f"added message: {name}"\n    print(line)\n')
    head = fixture.commit_fixture_changes("added prompt program")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, fixture.base_head)]])
    entries = [entry for entry in fixture.read_review_plan()["tool_message_to_agent_text_whole_pull_request"]
               if entry["path"] == "nn-systems/handoff/added-prompt-program.py"]
    check("an added file's prompt built in a local name needs approval, and its printed message does not",
          sorted((entry["label"], entry["needs_user_approval"]) for entry in entries)
          == [("line = in report()", False), ("prompt = in compose()", True)], entries)


def run_fast_read_command_cases(fixture):
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/agent-messages.py", BASELINE_FILE_CONTENTS["scripts/agent-messages.py"].replace("Old failure", "Middle failure"))
    earlier = fixture.commit_fixture_changes("earlier message")
    fixture.write_fixture_file("scripts/agent-messages.py", BASELINE_FILE_CONTENTS["scripts/agent-messages.py"].replace("Old failure", "New failure"))
    head = fixture.commit_fixture_changes("reworded message")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]])
    plan = fixture.read_review_plan()
    whole_entry = next(entry for entry in plan["tool_message_to_agent_text_whole_pull_request"] if entry["label"] == "raise in show_message()")
    delta_entry = next(entry for entry in plan["tool_message_to_agent_text_delta"] if entry["label"] == "raise in show_message()")
    command_prefix = "python3 nn-systems/cold-read/cold-read-fast-read.py --target "
    try:
        command_words = shlex.split(whole_entry["fast_read_command"])
    except ValueError:
        command_words = []  # An unquoted target can leave a quote unclosed; the case below then fails by name.
    target = (Path(command_words[3]) if len(command_words) == 6
              and command_words[4:] == ["--text-intended-reader-category", "agent-readable"] else Path())
    check("each listed message gets a fast-read command whose target holds its new text, "
          "read as agent-readable",
          whole_entry["fast_read_command"].startswith(command_prefix) and whole_entry["fast_read_target_error"] is None
          and target.is_relative_to(fixture.message_target_temporary_directory)
          and target.read_text(encoding="utf-8") == "New failure\n", whole_entry)
    check("the delta's entry for the same new text gets the same command",
          delta_entry["fast_read_command"] == whole_entry["fast_read_command"], delta_entry)
    text_result = fixture.run_review_plan(json_output=False)
    check("the text plan prints each command beside its message",
          text_result.returncode == 0
          and text_result.stdout.count("    cold-read-fast-read: " + whole_entry["fast_read_command"]) == 2, text_result)
    skeleton_path = fixture.control_directory / "fast-read-brief.md"
    skeleton_result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path))
    check("the brief skeleton carries each command",
          skeleton_result.returncode == 0
          and skeleton_path.read_text().count("cold-read-fast-read: " + whole_entry["fast_read_command"]) == 2,
          skeleton_result)

    blocked_temporary_directory = fixture.control_directory / "temporary-directory-with-target-directory-blocked"
    blocked_temporary_directory.mkdir()
    (blocked_temporary_directory / review_plan_module._message_reminder_hook.FAST_READ_TARGET_DIRECTORY_NAME).write_text(
        "a file where the target directory belongs\n", encoding="utf-8")
    saved_environment = fixture.environment
    fixture.environment = {**saved_environment, "TMPDIR": str(blocked_temporary_directory)}
    try:
        json_result = fixture.run_review_plan()
        text_result = fixture.run_review_plan(json_output=False)
    finally:
        fixture.environment = saved_environment
    blocked_plan = json.loads(json_result.stdout) if json_result.stdout else {}
    blocked_entries = blocked_plan.get("tool_message_to_agent_text_whole_pull_request", [])
    check("a target that cannot be written leaves the plan printed, the entry marked and exit 3, not a refusal's 1",
          json_result.returncode == 3 and bool(blocked_entries)
          and all(entry["fast_read_command"] is None and entry["fast_read_target_error"] for entry in blocked_entries)
          and "1 listed tool-message-to-agent has no cold-read-fast-read command, because its text" in json_result.stderr
          and "--target <that file's full path> --text-intended-reader-category agent-readable"
          in json_result.stderr, json_result)
    blocked_entry = blocked_entries[0] if blocked_entries else {
        "path": "", "line": 0, "new_text_as_agent_reads_it_with_placeholder_stand_ins": ""}
    file_name = review_plan_module._message_reminder_hook.fast_read_target_path(
        blocked_entry["path"], blocked_entry["new_text_as_agent_reads_it_with_placeholder_stand_ins"]).name
    listing_lines = [line for line in json_result.stderr.splitlines() if line.startswith("  ")]
    check("the message lists each message without a command once, by path, line and label, with the file name to write",
          listing_lines == [f"  {blocked_entry['path']}:{blocked_entry['line']}  label: {blocked_entry.get('label')}  file name: {file_name}"]
          and "a directory outside your checkout, such as one made with mktemp -d" in json_result.stderr, json_result.stderr)
    two_entries = [{"path": "a.py", "line": 3, "label": "raise in f()", "new_text": "one", "fast_read_target_file_name": "one.md"},
                   {"path": "a.py", "line": 3, "label": "print in f()", "new_text": "two", "fast_read_target_file_name": "two.md"}]
    check("the count reads right for more than one message",
          "2 listed tool-messages-to-agent have no cold-read-fast-read command, because their text"
          in review_plan_module.missing_fast_read_commands_message(two_entries))
    check("each entry carries the file name the message lists, so the message's file name finds its entry",
          all(entry["fast_read_target_file_name"] == review_plan_module._message_reminder_hook.fast_read_target_path(
                  entry["path"], entry["new_text_as_agent_reads_it_with_placeholder_stand_ins"]).name
              for entry in blocked_entries)
          and "whose fast_read_target_file_name is that file name" in json_result.stderr, json_result)
    check("the text plan says why a message has no command",
          text_result.returncode == 3
          and "cold-read-fast-read: none, because this message's text could not be written to a file: " in text_result.stdout,
          text_result)
    check("after a JSON run, the message says to use the JSON this run printed",
          "1. Use the plan this run printed as JSON on stdout." in json_result.stderr, json_result.stderr)
    text_stderr_lines = text_result.stderr.splitlines()
    rerun_index = next((index for index, line in enumerate(text_stderr_lines) if line.startswith("1. Get the plan as JSON")), None)
    try:
        rerun_words = shlex.split(text_stderr_lines[rerun_index + 1]) if rerun_index is not None else []
    except (ValueError, IndexError):
        rerun_words = []
    check("after a text run, the message gives this run's own command with --json and without --brief-skeleton",
          rerun_words == ["python3", "scripts/pull-request-review-plan.py",
                          "--pull-request", str(FIXTURE_PULL_REQUEST_NUMBER), "--repository", str(fixture.repository.resolve()),
                          "--github-repository", FIXTURE_GITHUB_REPOSITORY, "--json",
                          "--overview-write-architecture-overview-claim-check-report-directory",
                          str(review_plan_module.overview_claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_REPORT_DIRECTORY.resolve())],
          text_result.stderr)
    fixture.environment = {**saved_environment, "TMPDIR": str(blocked_temporary_directory)}
    try:
        relative_result = subprocess.run(
            [sys.executable, str(REVIEW_PLAN_SCRIPT), "--pull-request", str(FIXTURE_PULL_REQUEST_NUMBER),
             "--repository", "..", "--github-repository", FIXTURE_GITHUB_REPOSITORY],
            cwd=fixture.repository / "scripts", env=fixture.environment, capture_output=True, text=True, timeout=FIXTURE_SUBPROCESS_TIMEOUT_SECONDS)
    finally:
        fixture.environment = saved_environment
    relative_lines = relative_result.stderr.splitlines()
    relative_index = next((index for index, line in enumerate(relative_lines) if line.startswith("1. Get the plan as JSON")), None)
    try:
        relative_words = shlex.split(relative_lines[relative_index + 1]) if relative_index is not None else []
    except (ValueError, IndexError):
        relative_words = []
    check("run from a subdirectory with a relative --repository, the rerun command names the repository by its absolute path",
          relative_result.returncode == 3 and "--repository" in relative_words
          and relative_words[relative_words.index("--repository") + 1] == str(fixture.repository.resolve()),
          relative_result.stderr)

    hook_tempfile = review_plan_module._message_reminder_hook.tempfile
    saved_gettempdir = hook_tempfile.gettempdir

    def gettempdir_finding_no_usable_directory():
        raise FileNotFoundError(2, "No usable temporary directory found")
    hook_tempfile.gettempdir = gettempdir_finding_no_usable_directory
    try:
        try:
            unplaced = review_plan_module.entries_with_fast_read_commands(
                [{"path": "scripts/a.py", "line": 1, "label": "raise in f()", "new_text": "text",
                  "new_text_as_agent_reads_it_with_placeholder_stand_ins": "text"}])
        except OSError as escaped:
            unplaced = [{"escaped": f"{type(escaped).__name__}: {escaped}"}]
    finally:
        hook_tempfile.gettempdir = saved_gettempdir
    check("no usable temporary directory marks the entry, with its file name, instead of ending the run",
          len(unplaced) == 1 and unplaced[0].get("fast_read_command", "absent") is None
          and "FileNotFoundError" in (unplaced[0].get("fast_read_target_error") or "")
          and unplaced[0].get("fast_read_target_file_name")
          == review_plan_module._message_reminder_hook.fast_read_target_file_name("scripts/a.py", "text"), unplaced)


def write_named_cold_read_record(records_directory, name, target_text, *, report=True):
    """A cold-read-record as cold-read-fast-read.py leaves one: the frozen target under target/
    at its outside path, and the report when the read finished. target_text None leaves target/ empty."""
    record = records_directory / "cold-read-records" / name
    (record / "target").mkdir(parents=True)
    if target_text is not None:
        frozen = record / "target" / "tmp" / "tool-message-to-agent-fast-read-targets" / (name + ".md")
        frozen.parent.mkdir(parents=True)
        if isinstance(target_text, bytes):
            frozen.write_bytes(target_text)
        else:
            frozen.write_text(target_text, encoding="utf-8")
    if report:
        (record / "cold-read-fast-read.md").write_text("report\n", encoding="utf-8")
    return str(record)


def run_named_cold_read_record_cases(fixture):
    records_directory = fixture.repository.parent / "named-records-log-store"
    shutil.rmtree(records_directory, ignore_errors=True)
    matching = write_named_cold_read_record(records_directory, "sibling-message-2026-11-11", "  Sibling message\n   to reuse\n")
    superset = write_named_cold_read_record(records_directory, "nested-message-superset-2026-11-11",
                                            "Nested message kept, and more text the message does not hold\n")
    unfinished = write_named_cold_read_record(records_directory, "nested-message-unfinished-2026-11-11",
                                              "Nested message kept\n", report=False)
    empty_target = write_named_cold_read_record(records_directory, "empty-target-2026-11-11", None)
    undecodable = write_named_cold_read_record(records_directory, "undecodable-target-2026-11-11", b"\xff\xfe not text\n")
    absent = str(records_directory / "cold-read-records" / "never-written-2026-11-11")
    description = (f"Records: `nedlern@ned-box:{matching}`.\nAgain {matching}/ and {superset}: "
                   f"{unfinished}, ({empty_target}) {undecodable}; {absent}.\nAn abbreviation: .../nested-message-2026-11-11")
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("Sibling message to reuse")\n')
    fixture.write_fixture_file("scripts/nested-program.py", 'print("Nested message kept")\n')
    fixture.write_fixture_file("scripts/unnamed-program.py", 'print("Message no record holds")\n')
    head = fixture.commit_fixture_changes("messages with named records")
    fixture.configure_github_answers(head, description=description)
    plan = fixture.read_review_plan()
    entries = {entry["path"]: entry for entry in plan["tool_message_to_agent_text_whole_pull_request"]}
    sibling, nested = entries.get("scripts/sibling-program.py", {}), entries.get("scripts/nested-program.py", {})
    sibling_target = (fixture.message_target_temporary_directory / "tool-message-to-agent-fast-read-targets"
                      / sibling.get("fast_read_target_file_name", "absent"))
    check("a string whose named record's target file matches it once whitespace runs are one space gets the record's path, "
          "no command and no target file",
          sibling.get("cold_read_record") == matching and sibling.get("fast_read_command") is None
          and sibling.get("fast_read_target_error") is None and not sibling_target.exists(), sibling)
    check("a string that is only part of a named record's target file, or matches only a record with no report, keeps its command",
          nested.get("cold_read_record") is None and bool(nested.get("fast_read_command")), nested)
    unnamed = entries.get("scripts/unnamed-program.py", {})
    check("a string listed after one its named record covers still gets its own command",
          [path for path in entries if path in ("scripts/sibling-program.py", "scripts/unnamed-program.py")]
          == ["scripts/sibling-program.py", "scripts/unnamed-program.py"]
          and unnamed.get("cold_read_record") is None and bool(unnamed.get("fast_read_command")), unnamed)
    problems = {record["path"]: record["problem"] for record in plan["named_cold_read_records"]}
    check("each named record is read once, its path cut at the backtick, slash, colon, comma, semicolon, bracket or full stop "
          "that follows it, and an abbreviated path is not read",
          list(problems) == [matching, superset, unfinished, empty_target, undecodable, absent], list(problems))
    check("a named record that is used, or matches nothing, has no problem",
          problems.get(matching) is None and problems.get(superset) is None, problems)
    check("a named record with no report, an empty target/, an undecodable target or no directory is listed with its reason",
          problems.get(unfinished) == "it holds no cold-read-fast-read.md, so its cold-read-fast-read did not finish"
          and problems.get(empty_target) == "its target/ directory holds no file"
          and (problems.get(undecodable) or "").startswith("it could not be read: UnicodeDecodeError: ")
          and problems.get(absent) == "it is not a directory on this machine", problems)
    text_result = fixture.run_review_plan(json_output=False)
    check("the text plan gives the record's path in place of the command and names each record it could not use, "
          "and exits 0",
          text_result.returncode == 0
          and f"    cold-read-record named in the description: {matching}\n" in text_result.stdout
          and f"named cold-read-record not used: {absent}, because it is not a directory on this machine; "
              "the strings it would cover keep their cold-read-fast-read commands\n" in text_result.stdout
          and f"named cold-read-record not used: {matching}" not in text_result.stdout, text_result)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace("return 1", "return 2"))
    earlier = fixture.commit_fixture_changes("first reviewed head")
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("Sibling message to reuse")\n')
    head = fixture.commit_fixture_changes("message added in the fix round")
    fixture.configure_github_answers(head, reviews=[[fixture_review(101, earlier)]], description=f"Record: {matching}")
    plan = fixture.read_review_plan()
    delta = plan["tool_message_to_agent_text_delta"]
    check("a fix round's delta string gets its named record's path too",
          len(delta) == 1 and delta[0]["cold_read_record"] == matching and delta[0]["fast_read_command"] is None, delta)

    second = write_named_cold_read_record(records_directory, "second-message-2026-11-11", "Second message\n")
    adjacent = review_plan_module.named_cold_read_records_with_target_texts(f"Records: {matching},{second}.")
    check("two record paths joined by a comma and no space are read as two records",
          [record["path"] for record in adjacent] == [matching, second]
          and all(record["problem"] is None for record in adjacent), adjacent)
    for delimiter in (";", ":"):
        joined = review_plan_module.named_cold_read_records_with_target_texts(f"Records: {matching}{delimiter}{second}.")
        check(f"two record paths joined by {delimiter!r} and no space are read as two records",
              [record["path"] for record in joined] == [matching, second]
              and all(record["problem"] is None for record in joined), joined)

    names = review_plan_module.cold_read_record_names
    saved_lookup = names.cold_read_record_file_path_prefixed_name_else_name_before_prefix

    def lookup_denied(record_dir, name):
        raise PermissionError(13, "Permission denied", str(record_dir))
    names.cold_read_record_file_path_prefixed_name_else_name_before_prefix = lookup_denied
    try:
        try:
            denied = review_plan_module.named_cold_read_records_with_target_texts(f"Record: {matching}")
        except OSError as escaped:
            denied = [{"escaped": f"{type(escaped).__name__}: {escaped}"}]
    finally:
        names.cold_read_record_file_path_prefixed_name_else_name_before_prefix = saved_lookup
    check("a named record whose report lookup raises an OSError is listed with the reason instead of ending the run",
          len(denied) == 1 and denied[0].get("target_texts") == set()
          and (denied[0].get("problem") or "").startswith("it could not be read: PermissionError: "), denied)


def run_repository_and_output_cases(fixture):
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"open branch"'))
    head = fixture.commit_fixture_changes("open pull request with no merge commit")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("an open pull request diff base is the full origin/main commit hash",
          plan["diff_base"] == fixture.base_head and bool(re.fullmatch(r"[0-9a-fA-F]{40}", plan["diff_base"]))
          and "origin/main" in plan["diff_base_reason"] and "not merged" in plan["diff_base_reason"], plan)

    fixture.reset_fixture_to_base()
    for author, expected_text in [("mac-claude", "posts a COMMENT"), ("ned-review-merge", "approval is the one the merge needs"), ("another-login", "a normal review")]:
        fixture.configure_github_answers(fixture.base_head, author=author)
        plan = fixture.read_review_plan()
        check("posting rule for " + author, expected_text in plan["posting_rule"] and plan["author"] == author, plan)

    fixture.write_fixture_file("conflicting-example.txt", "pull request\n")
    fixture.write_fixture_file("côté notes.md", "pull request\n")
    head = fixture.commit_fixture_changes("pull request conflict")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("conflicting-example.txt", "main\n")
    fixture.write_fixture_file("côté notes.md", "main\n")
    main_head = fixture.commit_fixture_changes("main conflict")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)
    fixture.configure_github_answers(head, live_base=main_head)
    plan = fixture.read_review_plan()
    check("conflicting merged tree lists each path as stored, a non-ASCII name with a space included",
          plan["merged_tree"]["conflicting_paths"] == ["conflicting-example.txt", "côté notes.md"] and plan["merged_tree"]["error"] is None, plan)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"merged"'))
    head = fixture.commit_fixture_changes("pull request for merged diff")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("scripts/only-on-main.py", "VALUE = 1\n")
    first_parent = fixture.commit_fixture_changes("main before merge")
    fixture.git_command("merge", "-q", "--no-ff", "-m", "merge pull request", head)
    merge_commit = fixture.git_command("rev-parse", "HEAD")
    fixture.git_command("update-ref", "refs/remotes/origin/main", merge_commit)
    fixture.configure_github_answers(head, state="MERGED", merge_commit=merge_commit, live_base=merge_commit)
    plan = fixture.read_review_plan()
    check("a merged pull request uses the first parent and retains its own changes", plan["diff_base"] == first_parent and "first parent" in plan["diff_base_reason"] and [entry["path"] for entry in plan["changed_files"]] == ["scripts/example-program.py"], plan)

    fixture.configure_github_answers(head, live_base="b" * 40)
    plan = fixture.read_review_plan()
    check("a nonlocal GitHub base tip produces a stale-main warning", "behind GitHub's" in (plan["base_branch_behind_github_warning"] or "") and "fetch origin" in plan["base_branch_behind_github_warning"], plan)
    fixture.git_command("update-ref", "refs/remotes/origin/main", fixture.base_head)
    fixture.configure_github_answers(head, live_base=first_parent)
    plan = fixture.read_review_plan()
    check("a local GitHub base tip ahead of origin also warns", plan["base_branch_behind_github_warning"] is not None, plan)
    fixture.git_command("update-ref", "refs/remotes/origin/main", merge_commit)
    fixture.configure_github_answers(head, live_base=fixture.base_head)
    plan = fixture.read_review_plan()
    check("origin ahead of GitHub produces no stale warning", plan["base_branch_behind_github_warning"] is None, plan)

    fixture.reset_fixture_to_base()
    for path in ("scripts/sibling-program.py", "scripts/nested-program.py", "nn-systems/example/parent-program.py"):
        fixture.write_fixture_file(path, 'print("new")\n')
    fixture.write_fixture_file("scripts/example-program-test.py", 'EXPECTED = "new"\n')
    (fixture.repository / "scripts/sibling-program-test.py").unlink()
    # A deletion must not offer a nonexistent test; recreate it in a later case.
    head = fixture.commit_fixture_changes("associated tests with deleted sibling")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("test discovery includes changed tests and nested/parent test directories, excluding deleted tests", plan["test_files_to_run"] == ["nn-systems/tests/parent-program-test.py", "scripts/example-program-test.py", "scripts/tests/nested-program-test.py"], plan)
    fixture.write_fixture_file("scripts/sibling-program-test.py", "assert True\n")
    head = fixture.commit_fixture_changes("restore sibling test")
    fixture.configure_github_answers(head)
    plan = fixture.read_review_plan()
    check("changed programs discover sibling tests and results are sorted and deduplicated", plan["test_files_to_run"] == ["nn-systems/tests/parent-program-test.py", "scripts/example-program-test.py", "scripts/sibling-program-test.py", "scripts/tests/nested-program-test.py"], plan)
    text_result = fixture.run_review_plan(json_output=False)
    check("text output includes tier and posting rule", text_result.returncode == 0 and "tier: " in text_result.stdout and "posting rule: " in text_result.stdout, text_result)
    skeleton_path = fixture.control_directory / "review-brief.md"
    result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path))
    skeleton = skeleton_path.read_text()
    check("brief skeleton ends with the empty What to check heading", result.returncode == 0 and re.findall(r"^### .*$", skeleton, re.MULTILINE)[-1] == "### What to check" and skeleton.endswith("### What to check\n\n"), skeleton)
    check("brief creation still prints the usual JSON", json.loads(result.stdout) == plan, result.stdout)
    before_text = skeleton_path.read_bytes()
    result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path))
    check("an existing brief is refused and unchanged", refusal_has_expected_prefix(result) and skeleton_path.read_bytes() == before_text, result.stderr)
    result = fixture.run_review_plan("--brief-skeleton", str(fixture.control_directory / "missing-directory" / "brief.md"))
    check("a missing brief directory is refused", refusal_has_expected_prefix(result), result.stderr)

    # The split suite lands on main first, so the pull request changes only the
    # program and the parts are found by name, not as changed tests.
    fixture.reset_fixture_to_base()
    for path in ("scripts/sibling-program-launch-test.py", "scripts/tests/sibling-program-resume-test.py",
                 "tests/sibling-program-parent-directory-test.py", "scripts/sibling-programmer-test.py",
                 "scripts/sibling-program-test-fixture.py", "scripts/elsewhere/sibling-program-elsewhere-test.py"):
        fixture.write_fixture_file(path, "assert True\n")
    main_with_a_split_suite = fixture.commit_fixture_changes("a sibling suite split by topic lands on main")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_with_a_split_suite)
    fixture.write_fixture_file("scripts/sibling-program.py", 'print("new")\n')
    head = fixture.commit_fixture_changes("change the program whose suite was split")
    fixture.configure_github_answers(head, live_base=main_with_a_split_suite)
    plan = fixture.read_review_plan()
    check("a changed program discovers each part of its split suite in every test directory, and no file that only shares the name's start",
          plan["test_files_to_run"] == ["scripts/sibling-program-launch-test.py", "scripts/sibling-program-test.py",
                                        "scripts/tests/sibling-program-resume-test.py",
                                        "tests/sibling-program-parent-directory-test.py"], plan)

    # Git reads a pathspec relative to the -C directory, so each path-limited
    # git call needs a change here: a fenced Markdown block, tool-message-to-agent text
    # and a split suite.
    fixture.write_fixture_file("scripts/agent-messages.py", BASELINE_FILE_CONTENTS["scripts/agent-messages.py"].replace("Old", "New"))
    fixture.write_fixture_file("docs/review-note.md", BASELINE_FILE_CONTENTS["docs/review-note.md"].replace("print('old')", "print('new')"))
    head = fixture.commit_fixture_changes("changes that path-limited git calls must see")
    fixture.configure_github_answers(head, live_base=main_with_a_split_suite,
                                     description="#pull_request_review_plan_markdown_file_code_codex_review_tier_request docs/review-note.md")
    top_level_plan = fixture.read_review_plan()
    subdirectory_result = fixture.run_review_plan("--repository", str(fixture.repository / "scripts"))
    check("a run from a subdirectory of the checkout gives the top-level run's plan, tool-message-to-agent text, tiers and split suites included",
          subdirectory_result.returncode == 0 and json.loads(subdirectory_result.stdout) == top_level_plan
          and "scripts/sibling-program-launch-test.py" in top_level_plan["test_files_to_run"]
          and top_level_plan["tool_message_to_agent_text_whole_pull_request"]
          and any(entry["path"] == "docs/review-note.md" and entry["tier"] == "codex-review-and-head-tests-tier" for entry in top_level_plan["changed_files"]),
          subdirectory_result.stdout or subdirectory_result.stderr)


    # Under the double-underscore naming a changed x__common.py has its suite in x__common__test.py,
    # and a part of a split suite is x__common_<topic>__test.py.
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/a__common.py", "VALUE = 1\n")
    for path in ("scripts/a__common__test.py", "scripts/a__common_parsing__test.py",
                 "scripts/tests/a__common__test.py", "scripts/a__commoner__test.py"):
        fixture.write_fixture_file(path, "assert True\n")
    main_with_double_underscore_suites = fixture.commit_fixture_changes("double-underscore suites land on main")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_with_double_underscore_suites)
    fixture.write_fixture_file("scripts/a__common.py", "VALUE = 2\n")
    head = fixture.commit_fixture_changes("change the shared module")
    fixture.configure_github_answers(head, live_base=main_with_double_underscore_suites)
    plan = fixture.read_review_plan()
    check("a changed __common.py module discovers its __test.py suite, each part of its split suite and its tests "
          "directory's suite, and no file that only shares the name's start",
          plan["test_files_to_run"] == ["scripts/a__common__test.py", "scripts/a__common_parsing__test.py",
                                        "scripts/tests/a__common__test.py"], plan)

def run_several_pull_requests_cases(fixture):
    other_number = FIXTURE_PULL_REQUEST_NUMBER + 1
    first_header = f"==> --pull-request {FIXTURE_PULL_REQUEST_NUMBER} <==\n"
    other_header = f"==> --pull-request {other_number} <==\n"
    both = (FIXTURE_PULL_REQUEST_NUMBER, other_number)
    other_control_path = fixture.control_directory / f"pull-request-{other_number}.json"

    fixture.reset_fixture_to_base()
    payload = json.loads(json.loads((fixture.control_directory / "pull-request.json").read_text(encoding="utf-8"))["stdout"])
    fixture.set_github_response(other_control_path.name, {**payload, "number": other_number, "author": {"login": "mac-claude"}})
    alone = [fixture.run_review_plan(pull_requests=(number,), json_output=False) for number in both]
    together = fixture.run_review_plan(pull_requests=both, json_output=False)
    check("several pull requests print each plan as it prints alone, under its header, in the order given",
          together.returncode == 0 and alone[0].stdout != alone[1].stdout
          and together.stdout == first_header + alone[0].stdout + other_header + alone[1].stdout,
          together.stdout + together.stderr)
    check("one pull request prints no header", "==>" not in alone[0].stdout + alone[0].stderr, alone[0].stdout)
    in_json = fixture.run_review_plan(pull_requests=both)
    check("several pull requests with --json print each plan's JSON under its header",
          [json.loads(part) for part in in_json.stdout.removeprefix(first_header).split(other_header)]
          == [json.loads(fixture.run_review_plan(pull_requests=(number,)).stdout) for number in both],
          in_json.stdout + in_json.stderr)

    skeleton_path = fixture.control_directory / "several-pull-requests-brief.md"
    result = fixture.run_review_plan("--brief-skeleton", str(skeleton_path), pull_requests=both)
    check("several pull requests with --brief-skeleton are refused, with no plan and no skeleton",
          refusal_has_expected_prefix(result) and not result.stdout and not skeleton_path.exists(),
          result.stdout + result.stderr)

    fixture.set_github_response("pull-request.json", stdout="", exit_code=1, stderr="not logged in\n")
    result = fixture.run_review_plan(pull_requests=both, json_output=False)
    check("a refused pull request leaves the other's plan printed and the exit code 1",
          result.returncode == 1 and result.stdout == first_header + other_header + alone[1].stdout
          and "not logged in" in result.stderr.split(other_header)[0], result.stdout + result.stderr)
    real_plan = review_plan_module.compute_pull_request_review_plan

    def plan_with_defect_for_first(arguments):
        if arguments.pull_request == FIXTURE_PULL_REQUEST_NUMBER:
            raise KeyError("injected defect")
        return real_plan(arguments)
    review_plan_module.compute_pull_request_review_plan = plan_with_defect_for_first
    stdout, stderr = io.StringIO(), io.StringIO()
    environment_before = dict(os.environ)
    try:
        os.environ.update(fixture.environment)
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = review_plan_module.main(
                ["--pull-request", str(both[0]), "--pull-request", str(both[1]), "--repository", str(fixture.repository),
                 "--github-repository", FIXTURE_GITHUB_REPOSITORY])
    finally:
        os.environ.clear()
        os.environ.update(environment_before)
        review_plan_module.compute_pull_request_review_plan = real_plan
    check("a program defect on one of several pull requests counts as exit 2 and leaves the other's plan printed",
          exit_code == 2 and "injected defect" in stderr.getvalue()
          and stdout.getvalue() == first_header + other_header + alone[1].stdout,
          stdout.getvalue() + stderr.getvalue())
    other_control_path.unlink()


def run_refusal_and_call_shape_cases(fixture):
    fixture.reset_fixture_to_base()
    git_refusal_message_text = ""
    try:
        review_plan_module.required_git_output(fixture.repository, "rev-parse", "--verify", "no-such-revision-for-review-plan")
    except review_plan_module.ReviewPlanRefusal as failure:
        git_refusal_message_text = str(failure)
    git_revision_fetch_instruction = next((line for line in git_refusal_message_text.splitlines()
                                           if line.startswith("If git says it cannot find a revision: run ")), "")
    check("a required git refusal names the revision fetch and separate fallback instruction",
          bool(re.search(r"`[^`]*fetch origin[^`]*`", git_revision_fetch_instruction))
          and "Otherwise: tell the user what git said." in git_refusal_message_text.splitlines(), git_refusal_message_text)

    fixture.reset_fixture_to_base()
    fixture.set_github_response("pull-request.json", stdout="", exit_code=1, stderr="not logged in\nmore detail\n")
    result = fixture.run_review_plan()
    check("a gh exit one is a refusal with conditional instructions", refusal_has_expected_prefix(result) and "not logged in" in result.stderr and "If gh says" in result.stderr, result.stderr)
    fixture.configure_github_answers("c" * 40)
    result = fixture.run_review_plan()
    check("a nonlocal head is refused with a fetch that creates no branch", refusal_has_expected_prefix(result) and f"fetch origin pull/{FIXTURE_PULL_REQUEST_NUMBER}/head`" in result.stderr, result.stderr)
    result = fixture.run_review_plan("--unknown-argument")
    check("malformed arguments are a refusal", refusal_has_expected_prefix(result), result.stderr)
    result = fixture.run_review_plan(pull_requests=(0,))
    check("a nonpositive pull request is refused", refusal_has_expected_prefix(result), result.stderr)
    result = fixture.run_review_plan("--repository", str(fixture.control_directory))
    check("a directory outside git is refused", refusal_has_expected_prefix(result) and "not inside a git repository" in result.stderr, result.stderr)
    result = fixture.run_review_plan("--repository", str(fixture.repository / ".git"))
    check("a .git directory is refused as outside a checkout", refusal_has_expected_prefix(result) and "not inside a git repository" in result.stderr, result.stderr)
    bare_repository = fixture.repository.parent / "bare-repository"
    fixture.git_command("init", "-q", "--bare", str(bare_repository))
    result = fixture.run_review_plan("--repository", str(bare_repository))
    check("a bare repository is refused as outside a checkout", refusal_has_expected_prefix(result) and "not inside a git repository" in result.stderr, result.stderr)
    for control_name, stdout in [("pull-request.json", "not json"), ("reviews.json", "[{}]"),
                                 ("comments.json", '[[{"pull_request_review_id":"invalid"}]]'),
                                 ("branch.json", '{"commit":{}}')]:
        fixture.configure_github_answers(fixture.base_head)
        fixture.set_github_response(control_name, stdout=stdout)
        result = fixture.run_review_plan()
        check("unexpected gh data is refused for " + control_name, refusal_has_expected_prefix(result) and "unexpected JSON" in result.stderr, result.stderr)
    fixture.configure_github_answers(fixture.base_head, state="MERGED", merge_commit="d" * 40)
    result = fixture.run_review_plan()
    check("a nonlocal merged commit is refused with fetch origin", refusal_has_expected_prefix(result) and "merge commit" in result.stderr and "fetch origin`" in result.stderr, result.stderr)
    fixture.configure_github_answers(fixture.base_head, base_branch="topic-base")
    result = fixture.run_review_plan()
    check("a missing origin base branch is refused", refusal_has_expected_prefix(result) and "origin/topic-base" in result.stderr and "fetch origin`" in result.stderr, result.stderr)
    fixture.git_command("update-ref", "refs/remotes/origin/topic-base", fixture.base_head)
    fixture.git_command("update-ref", "-d", "refs/remotes/origin/main")
    result = fixture.run_review_plan()
    check("a missing origin/main is refused even for another base branch", refusal_has_expected_prefix(result) and "origin/main" in result.stderr, result.stderr)
    fixture.reset_fixture_to_base()
    fixture.configure_github_answers(fixture.base_head, base_branch="topic/base")
    fixture.git_command("update-ref", "refs/remotes/origin/topic/base", fixture.base_head)
    plan = fixture.read_review_plan()
    check("a base branch with a slash works through the branch API", plan["base_branch"] == "topic/base", plan)
    calls = [json.loads(line) for line in (fixture.control_directory / "calls.jsonl").read_text().splitlines()]
    prefix = f"repos/{FIXTURE_GITHUB_REPOSITORY}"
    accepted_calls = [
        ["pr", "view", str(FIXTURE_PULL_REQUEST_NUMBER), "--repo", FIXTURE_GITHUB_REPOSITORY,
         "--json", "number,title,url,state,author,headRefOid,baseRefName,mergeCommit,body,mergeable"],
        ["api", "--paginate", "--slurp", f"{prefix}/pulls/{FIXTURE_PULL_REQUEST_NUMBER}/reviews"],
        ["api", "--paginate", "--slurp", f"{prefix}/pulls/{FIXTURE_PULL_REQUEST_NUMBER}/comments"],
        *[["api", f"{prefix}/branches/{base}"] for base in ("main", "topic-base", "topic%2Fbase")],
        # The two read-only reads of each pull request run_replaces_line_cases replaces.
        *[call for replaced in (700, 800) for call in (
            ["pr", "view", str(replaced), "--repo", FIXTURE_GITHUB_REPOSITORY, "--json", "url,body"],
            ["api", "--paginate", "--slurp", f"{prefix}/pulls/{replaced}/reviews"])],
    ]
    check("every gh call is one of the four read-only shapes with the requested repository", bool(calls) and all(call in accepted_calls for call in calls) and all(shape in calls for shape in accepted_calls[:4]), calls)


def run_git_failure_cases(fixture):
    """A git failure stops the plan with git's words instead of reading as an absent commit or file."""
    def refused_with_git_failure(result):
        return refusal_has_expected_prefix(result) and "fatal: injected repository failure" in result.stderr

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("docs/review-note.md", "Changed prose.\n\n```python\nprint('new')\n```\n")
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"] + "VALUE = 2\n")
    fixture.write_fixture_file("scripts/example-program-test.py", "print('test')\n")
    head = fixture.commit_fixture_changes("change prose, a program and its test")
    # The request makes the plan read docs/review-note.md, which the git failures below need.
    fixture.configure_github_answers(head, description="#pull_request_review_plan_markdown_file_code_codex_review_tier_request docs/review-note.md")
    plan = fixture.read_review_plan()
    check("the git failure cases' control plan runs the changed program's test",
          plan["test_files_to_run"] == ["scripts/example-program-test.py"], plan)

    result = fixture.run_review_plan_with_git_failing_on("rev-parse", f"{head}^{{commit}}")
    check("git failing while looking up the head is refused with git's error, not as a head missing from the repository",
          refused_with_git_failure(result) and "is not in the repository" not in result.stderr, result.stderr)
    result = fixture.run_review_plan_with_git_failing_on("ls-tree", head, "docs/review-note.md")
    check("git failing while looking for a changed file is refused, not read as the file being absent",
          refused_with_git_failure(result) and not result.stdout, result.stderr + result.stdout)
    result = fixture.run_review_plan_with_git_failing_on("show", f"{head}:docs/review-note.md")
    check("git failing while reading a changed file that is there is refused",
          refused_with_git_failure(result) and not result.stdout, result.stderr + result.stdout)
    result = fixture.run_review_plan_with_git_failing_on("ls-tree", head, "scripts/example-program-test.py")
    check("git failing while looking for test files is refused, not a plan that leaves the test out",
          refused_with_git_failure(result) and not result.stdout, result.stderr + result.stdout)


FIXTURE_OVERVIEW_PATH = "docs/nedsnodes-wiki/nedsnodes-example-architecture-overview.md"
FIXTURE_HOW_TO_PAGE_PATH = "docs/nedsnodes-wiki/nedsnodes-how-to-write-an-architecture-overview.md"


def run_architecture_overview_claim_check_cases(fixture):
    """Rule 4: an overview the pull request adds or changes needs a report showing no must-fix claim remains."""
    claim_check = review_plan_module.overview_claim_check
    report_directory = fixture.repository.parent / "claim-check-reports"
    flag = ["--overview-write-architecture-overview-claim-check-report-directory", str(report_directory)]

    def write_report(blob, result, stamp):
        directory = claim_check.overview_write_architecture_overview_claim_check_report_directory_for_overview(report_directory, FIXTURE_OVERVIEW_PATH)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{blob}-{stamp}.md").write_text(
            f"overview: {FIXTURE_OVERVIEW_PATH}\n{claim_check.RESULT_LINE_PREFIX}{result}\n\nVERDICT 1 supported: x\n",
            encoding="utf-8")

    fixture.reset_fixture_to_base()
    shutil.rmtree(report_directory, ignore_errors=True)
    fixture.write_fixture_file(FIXTURE_OVERVIEW_PATH, "# Example overview\n\nThe example system.\n")
    head = fixture.commit_fixture_changes("add an overview of nn-systems/example")
    fixture.configure_github_answers(head)
    blob = fixture.git_command("rev-parse", f"{head}:{FIXTURE_OVERVIEW_PATH}")
    result = fixture.run_review_plan(*flag)
    check("an added overview with no claim-check report is refused, naming the head's 12-character short hash, the overview and the command that checks it",
          content_refusal_has_expected_prefix(result) and not result.stdout
          and f"the overview's text at head {head[:12]} shows that no " in result.stderr
          and f"{FIXTURE_OVERVIEW_PATH} (git blob {blob[:12]} at head): looked " in result.stderr
          and "newest report found: none" in result.stderr
          and f"--overview {FIXTURE_OVERVIEW_PATH}\n" in result.stderr, result.stderr)
    write_report("0" * 40, claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_ALL_CLAIMS_SUPPORTED, "2026-01-01T00-00-00-000000Z")
    result = fixture.run_review_plan(*flag)
    check("a report for another text of the overview does not clear the refusal",
          content_refusal_has_expected_prefix(result) and "newest report found: none" in result.stderr, result.stderr)
    write_report(blob, claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_ALL_CLAIMS_SUPPORTED, "2026-01-01T00-00-00-000000Z")
    write_report(blob, "must-fix claims remain: 1 must-fix, 0 fix-later, 0 nit", "2026-01-02T00-00-00-000000Z")
    result = fixture.run_review_plan(*flag)
    check("the newest report decides, so a later report with a must-fix claim remaining is refused and named",
          content_refusal_has_expected_prefix(result) and "whose result is: must-fix claims remain: 1 must-fix" in result.stderr, result.stderr)
    write_report(blob, claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_NO_MUST_FIX_CLAIM_REMAINS, "2026-01-02T12-00-00-000000Z")
    result = fixture.run_review_plan(*flag)
    check("a newest report showing no must-fix claim remains lets the plan through",
          result.returncode == 0 and json.loads(result.stdout)["head"] == head, result.stderr)
    write_report(blob, "malformed: no VERDICT line", "2026-01-02T18-00-00-000000Z")
    result = fixture.run_review_plan(*flag)
    check("a newest report that is malformed is refused",
          content_refusal_has_expected_prefix(result) and "whose result is: malformed" in result.stderr, result.stderr)
    write_report(blob, claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_ALL_CLAIMS_SUPPORTED, "2026-01-03T00-00-00-000000Z")
    result = fixture.run_review_plan(*flag)
    check("a newest report showing every claim supported lets the plan through",
          result.returncode == 0 and json.loads(result.stdout)["head"] == head, result.stderr)
    fixture.configure_github_answers(head, state="MERGED", merge_commit=head)
    shutil.rmtree(report_directory)
    result = fixture.run_review_plan(*flag)
    check("a merged pull request that changed an overview is not refused", result.returncode == 0, result.stderr)

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file(FIXTURE_HOW_TO_PAGE_PATH, "# How to write one\n")
    fixture.write_fixture_file("docs/nedsnodes-wiki/nedsnodes-nosystem-architecture-overview.md", "# No system\n")
    head = fixture.commit_fixture_changes("pages the template matches with no nn-systems directory")
    fixture.configure_github_answers(head)
    result = fixture.run_review_plan(*flag)
    check("the how-to page and a page naming no directory under nn-systems/ are not overviews, so they are not refused",
          result.returncode == 0, result.stderr)
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file(FIXTURE_OVERVIEW_PATH, "# Example overview\n")
    with_overview = fixture.commit_fixture_changes("overview on main")
    fixture.git_command("update-ref", "refs/remotes/origin/main", with_overview)
    (fixture.repository / FIXTURE_OVERVIEW_PATH).unlink()
    head = fixture.commit_fixture_changes("delete the overview")
    fixture.configure_github_answers(head, live_base=with_overview)
    result = fixture.run_review_plan(*flag)
    check("a pull request that deletes an overview is not refused", result.returncode == 0, result.stderr)
    fixture.reset_fixture_to_base()


def run_architecture_overview_checked_against_commit_cases(fixture):
    """Rule 4: an overview's **Checked against:** commit must hold the code it describes at head: a commit of main when the pull request changes none of that code, or else a commit of the head's history after which none of that code changes."""
    claim_check = review_plan_module.overview_claim_check
    report_directory = fixture.repository.parent / "checked-against-claim-check-reports"
    flag = ["--overview-write-architecture-overview-claim-check-report-directory", str(report_directory)]

    def write_overview_with_report(named, path=FIXTURE_OVERVIEW_PATH):
        last_line = f"**Checked against:** commit [{named}](https://github.com/nedsnodes/nedsnodes/commit/{named})\n" if named else ""
        text = ("# Example overview\n\nIt is not `scripts/sibling-program.py`.\n\n## Components\n\n"
                "- `nn-systems/example/parent-program.py`: the program.\n"
                "- `scripts/example-program.py`: a shared script.\n- `config`: its settings.\n"
                "- `claude`, run by `~/bin/x` and `/usr/bin/y`.\n\n"
                "## Invariants\n\n- `scripts/sibling-program.py` is mentioned, not a component.\n\n" + last_line)
        fixture.write_fixture_file(path, text)
        blob = fixture.git_command("hash-object", "-w", path)
        directory = claim_check.overview_write_architecture_overview_claim_check_report_directory_for_overview(report_directory, path)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{blob}-2026-01-01T00-00-00-000000Z.md").write_text(
            f"overview: {path}\n{claim_check.RESULT_LINE_PREFIX}"
            f"{claim_check.OVERVIEW_WRITE_ARCHITECTURE_OVERVIEW_CLAIM_CHECK_RESULT_ALL_CLAIMS_SUPPORTED}\n", encoding="utf-8")

    def commit_overview_naming(named):
        write_overview_with_report(named)
        head = fixture.commit_fixture_changes("overview checked against the named commit")
        fixture.configure_github_answers(head)
        return head

    def change_and_commit(path, content):
        fixture.write_fixture_file(path, content)
        head = fixture.commit_fixture_changes("change " + path)
        fixture.configure_github_answers(head)
        return head

    def refused_for_checked_against(result, overview_path=FIXTURE_OVERVIEW_PATH):
        return (content_refusal_has_expected_prefix(result) and not result.stdout
                and "whose **Checked against:** commit does not hold the code the overview describes" in result.stderr
                and f"--overview {overview_path}\n" in result.stderr)

    fixture.reset_fixture_to_base()
    shutil.rmtree(report_directory, ignore_errors=True)
    code_commit = change_and_commit("nn-systems/example/parent-program.py", 'print("new")\n')
    commit_overview_naming(code_commit)
    result = fixture.run_review_plan(*flag)
    check("an overview naming the pull request's own code commit, with no code it describes changed after it, lets the plan through",
          result.returncode == 0, result.stderr)
    change_and_commit("nn-systems/example/example-design.md", "Design prose.\n")
    change_and_commit("scripts/sibling-program.py", 'print("new")\n')
    result = fixture.run_review_plan(*flag)
    check("a later change to a .md file under nn-systems/<system>/, or to a path named outside the Components section, lets the plan through",
          result.returncode == 0, result.stderr)

    fixture.reset_fixture_to_base()
    code_commit = change_and_commit("scripts/example-program.py", "VALUE = 'first'\n")
    commit_overview_naming(code_commit)
    head = change_and_commit("scripts/example-program.py", "VALUE = 'second'\n")
    result = fixture.run_review_plan(*flag)
    check("a later commit changing a component the Components section names outside nn-systems/ is refused, naming the path",
          refused_for_checked_against(result)
          and f"names commit {code_commit}, and later commits of the pull request change code the overview describes: "
              "scripts/example-program.py." in result.stderr, result.stderr)
    result = fixture.run_review_plan_with_git_failing_on("diff", code_commit, head)
    check("git failing while listing the paths changed after the named commit is refused with git's error, not a plan",
          refusal_has_expected_prefix(result) and "fatal: injected repository failure" in result.stderr and not result.stdout,
          result.stderr + result.stdout)

    fixture.reset_fixture_to_base()
    code_commit = change_and_commit("scripts/example-program.py", "VALUE = 'first'\n")
    commit_overview_naming(code_commit)
    fixture.git_command("mv", "scripts/example-program.py", "scripts/renamed-program.py")
    fixture.configure_github_answers(fixture.commit_fixture_changes("rename the component"))
    result = fixture.run_review_plan(*flag)
    check("a later commit renaming a component the Components section names away from its path is refused, naming the old path",
          refused_for_checked_against(result) and "change code the overview describes: scripts/example-program.py." in result.stderr,
          result.stderr)

    fixture.reset_fixture_to_base()
    code_commit = change_and_commit("config/settings.conf", "value = first\n")
    commit_overview_naming(code_commit)
    change_and_commit("config/settings.conf", "value = second\n")
    result = fixture.run_review_plan(*flag)
    check("a later commit changing a file under a root-level component the Components section names with no slash is refused",
          refused_for_checked_against(result) and "change code the overview describes: config/settings.conf." in result.stderr,
          result.stderr)

    fixture.reset_fixture_to_base()
    code_commit = change_and_commit("nn-systems/example/parent-program.py", 'print("first")\n')
    commit_overview_naming(code_commit)
    change_and_commit("nn-systems/example/unlisted-program.py", 'print("new")\n')
    result = fixture.run_review_plan(*flag)
    check("a later commit adding a program under nn-systems/<system>/ that the overview does not list is refused",
          refused_for_checked_against(result) and "nn-systems/example/unlisted-program.py." in result.stderr, result.stderr)

    fixture.reset_fixture_to_base()
    side_commit = change_and_commit("nn-systems/example/parent-program.py", 'print("side")\n')
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    commit_overview_naming(side_commit)
    result = fixture.run_review_plan(*flag)
    head = fixture.git_command("rev-parse", "HEAD")
    check("an overview naming a commit off main that is not in the head's history is refused",
          refused_for_checked_against(result) and f"describes at head {head[:12]}, so no plan" in result.stderr
          and f"names commit {side_commit}, which is not in the history of head {head[:12]}.\n" in result.stderr, result.stderr)
    second_overview_path = "docs/nedsnodes-wiki/nedsnodes-second-architecture-overview.md"
    for first_named, case in ((None, "has no **Checked against:** line"), (fixture.base_head, "names a commit of main"),
                              (side_commit, "is refused too")):
        fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
        fixture.git_command("clean", "-fdq")
        fixture.write_fixture_file("nn-systems/second/second-program.py", 'print("second")\n')
        write_overview_with_report(first_named)
        write_overview_with_report(side_commit, second_overview_path)
        fixture.configure_github_answers(fixture.commit_fixture_changes("two overviews"))
        result = fixture.run_review_plan(*flag)
        check(f"a second overview naming a commit off the head's history is refused when the first overview {case}",
              refused_for_checked_against(result, second_overview_path)
              and f"{second_overview_path} names commit {side_commit}, which is not in the history" in result.stderr
              and (f"{FIXTURE_OVERVIEW_PATH} names commit" in result.stderr) == (first_named == side_commit), result.stderr)
    fixture.reset_fixture_to_base()
    commit_overview_naming("f" * 40)
    result = fixture.run_review_plan(*flag)
    check("an overview naming a commit the repository does not hold is refused as not in the head's history",
          refused_for_checked_against(result) and "which is not in the history of head" in result.stderr, result.stderr)

    fixture.reset_fixture_to_base()
    commit_overview_naming(fixture.base_head)
    change_and_commit("scripts/example-program.py", "VALUE = 'later'\n")
    change_and_commit("nn-systems/example/unlisted-program.py", 'print("new")\n')
    result = fixture.run_review_plan(*flag)
    check("an overview naming a commit of main is refused when the pull request changes code the overview describes, naming each path",
          refused_for_checked_against(result)
          and f"names commit {fixture.base_head} of main, and this pull request changes code the overview describes: "
              "nn-systems/example/unlisted-program.py, scripts/example-program.py." in result.stderr, result.stderr)

    fixture.reset_fixture_to_base()
    commit_overview_naming(fixture.base_head)
    change_and_commit("nn-systems/example/example-design.md", "Design prose.\n")
    change_and_commit("scripts/sibling-program.py", 'print("new")\n')
    result = fixture.run_review_plan(*flag)
    check("an overview naming a commit of main lets the plan through when the pull request changes only a .md file under "
          "nn-systems/<system>/ and a path named outside the Components section", result.returncode == 0, result.stderr)

    fixture.reset_fixture_to_base()
    main_code_commit = change_and_commit("scripts/example-program.py", "VALUE = 'on main'\n")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_code_commit)
    fixture.git_command("checkout", "-q", "--detach", main_code_commit)
    commit_overview_naming(fixture.base_head)
    result = fixture.run_review_plan(*flag)
    check("an overview naming an older commit of main is not refused for code main changed after it, which a refresh handles",
          result.returncode == 0, result.stderr)
    fixture.reset_fixture_to_base()


def pull_request_reads_logged(fixture):
    calls = [json.loads(line) for line in (fixture.control_directory / "calls.jsonl").read_text().splitlines()]
    return [call for call in calls if call[:2] == ["pr", "view"]]


def run_merge_into_main_conflict_check_result_cases(fixture):
    result_field = review_plan_module.MERGE_INTO_MAIN_CONFLICT_CHECK_RESULT_FIELD
    full_read = ["pr", "view", str(FIXTURE_PULL_REQUEST_NUMBER), "--repo", FIXTURE_GITHUB_REPOSITORY,
                 "--json", review_plan_module.GITHUB_PULL_REQUEST_FIELDS]
    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("scripts/example-program.py", BASELINE_FILE_CONTENTS["scripts/example-program.py"].replace('"old"', '"edited by the pull request"'))
    head = fixture.commit_fixture_changes("edit a file main renames")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.git_command("mv", "scripts/example-program.py", "scripts/example_program.py")
    main_head = fixture.commit_fixture_changes("rename the file on main")
    fixture.git_command("update-ref", "refs/remotes/origin/main", main_head)

    fixture.configure_github_answers(head, live_base=main_head)
    plan = fixture.read_review_plan()
    check("a head git merges cleanly and GitHub reports MERGEABLE gets CLEAN",
          plan["merged_tree"][result_field] == "CLEAN" and not plan["merged_tree"]["conflicting_paths"], plan["merged_tree"])

    fixture.configure_github_answers(head, live_base=main_head, mergeable="CONFLICTING")
    plan = fixture.read_review_plan()
    check("a head git merges cleanly across main's rename but GitHub reports CONFLICTING gets CONFLICT",
          plan["merged_tree"][result_field] == "CONFLICT" and not plan["merged_tree"]["conflicting_paths"], plan["merged_tree"])
    text = fixture.run_review_plan(json_output=False).stdout
    check("the text plan's merged tree line shows the result and GitHub's answer before git's",
          f"merged tree: CONFLICT: GitHub reports CONFLICTING; git merge-tree merges cleanly into tree {plan['merged_tree']['tree']}\n" in text, text)

    (fixture.control_directory / "calls.jsonl").unlink(missing_ok=True)
    fixture.configure_github_answers(head, live_base=main_head, mergeable="UNKNOWN")
    (fixture.control_directory / "pull-request-answers-in-order.json").write_text(json.dumps([
        {"stdout": json.dumps(fixture_pull_request(head, mergeable="UNKNOWN"))},
        {"stdout": json.dumps(fixture_pull_request(head, mergeable="CONFLICTING"))}]))
    plan = fixture.read_review_plan()
    reads = pull_request_reads_logged(fixture)
    shared_read_again = ["pr", "view", str(FIXTURE_PULL_REQUEST_NUMBER),
                         "--json", review_plan_module.branch_conflict_check.GITHUB_MERGEABLE_READ_FIELDS,
                         "--repo", FIXTURE_GITHUB_REPOSITORY]
    check("an open pull request whose first read is UNKNOWN is read again by the shared mergeable read until GitHub answers",
          plan["merged_tree"][result_field] == "CONFLICT" and reads == [full_read, shared_read_again],
          f"{plan['merged_tree']} {reads}")

    fixture.reset_fixture_to_base()
    fixture.write_fixture_file("conflicting-example.txt", "pull request\n")
    conflicting_head = fixture.commit_fixture_changes("pull request conflict")
    fixture.git_command("checkout", "-q", "--detach", fixture.base_head)
    fixture.write_fixture_file("conflicting-example.txt", "main\n")
    conflicting_main = fixture.commit_fixture_changes("main conflict")
    fixture.git_command("update-ref", "refs/remotes/origin/main", conflicting_main)
    (fixture.control_directory / "calls.jsonl").unlink(missing_ok=True)
    fixture.configure_github_answers(conflicting_head, live_base=conflicting_main, mergeable="UNKNOWN")
    plan = fixture.read_review_plan()
    reads = pull_request_reads_logged(fixture)
    check("a head git merge-tree finds conflicting gets CONFLICT without reading GitHub again",
          plan["merged_tree"][result_field] == "CONFLICT" and reads == [full_read], f"{plan['merged_tree']} {reads}")

    fixture.reset_fixture_to_base()
    (fixture.control_directory / "calls.jsonl").unlink(missing_ok=True)
    fixture.configure_github_answers(fixture.base_head, state="CLOSED", mergeable="UNKNOWN")
    plan = fixture.read_review_plan()
    reads = pull_request_reads_logged(fixture)
    check("a pull request that is not open keeps GitHub's first answer, UNKNOWN, and is not read again",
          plan["merged_tree"][result_field] == "UNKNOWN" and reads == [full_read], f"{plan['merged_tree']} {reads}")

    fixture.reset_fixture_to_base()
    fixture.configure_github_answers(fixture.base_head, mergeable="SOMETHING-NEW")
    result = fixture.run_review_plan()
    check("a mergeable answer other than MERGEABLE, CONFLICTING or UNKNOWN is refused as unexpected JSON",
          refusal_has_expected_prefix(result) and "unexpected JSON" in result.stderr, result.stderr)

    fixture.reset_fixture_to_base()
    fixture.git_command("update-ref", "refs/remotes/origin/topic-base", fixture.base_head)
    (fixture.control_directory / "calls.jsonl").unlink(missing_ok=True)
    fixture.configure_github_answers(fixture.base_head, base_branch="topic-base", mergeable="CONFLICTING")
    plan = fixture.read_review_plan()
    text = fixture.run_review_plan(json_output=False).stdout
    check("a pull request into another base branch gets git merge-tree's answer alone, since GitHub's is about that branch",
          plan["merged_tree"][result_field] == "CLEAN"
          and "merged tree: CLEAN: GitHub not asked, since its mergeable is about merging into topic-base, not main; "
              "git merge-tree merges cleanly into tree " in text, f"{plan['merged_tree']}\n{text}")
    fixture.git_command("update-ref", "-d", "refs/remotes/origin/topic-base")

    fixture.reset_fixture_to_base()
    fixture.git_command("update-ref", "refs/remotes/origin/topic-base", fixture.base_head)
    for mergeable in ("CONFLICTING", "UNKNOWN", "MERGEABLE"):
        fixture.configure_github_answers(fixture.base_head, base_branch="topic-base", mergeable=mergeable)
        result = fixture.run_review_plan_with_git_failing_on("merge-tree")
        plan = json.loads(result.stdout) if result.returncode == 0 else {}
        check(f"a pull request into another base branch whose git merge-tree fails gets UNREADABLE, not CLEAN, "
              f"with GitHub answering {mergeable} about that branch",
              plan.get("merged_tree", {}).get(result_field) == "UNREADABLE",
              f"exit {result.returncode}\n{result.stdout}\n{result.stderr}")
    fixture.git_command("update-ref", "-d", "refs/remotes/origin/topic-base")

    tree_only_output = fixture.git_command("rev-parse", fixture.base_head + "^{tree}").strip() + "\0"
    for base_branch in ("main", "topic-base"):
        with unittest.mock.patch.object(
                review_plan_module, "run_git_in_repository",
                return_value=subprocess.CompletedProcess([], 1, stdout=tree_only_output, stderr="")):
            merged_tree = review_plan_module.merged_tree_against_origin_main(
                fixture.repository, fixture_pull_request(fixture.base_head, base_branch=base_branch, mergeable="MERGEABLE"),
                lambda: (0, "MERGEABLE"), sleep=lambda _seconds: None)
        check(f"git merge-tree exiting 1 with no conflicted path named gets CONFLICT into {base_branch}, "
              "since exit 1 is git's conflict answer",
              merged_tree[result_field] == "CONFLICT" and merged_tree["conflicting_paths"] == []
              and review_plan_module.merged_tree_summary(merged_tree, base_branch)
              == "CONFLICT with origin/main: git merge-tree exits 1 but names no conflicted path", merged_tree)

    fixture.reset_fixture_to_base()
    fixture.configure_github_answers(fixture.base_head, mergeable="CONFLICTING")
    result = fixture.run_review_plan_with_git_failing_on("merge-tree")
    plan = json.loads(result.stdout) if result.returncode == 0 else {}
    check("when git merge-tree fails, the result is GitHub's answer and the error is kept",
          plan.get("merged_tree", {}).get(result_field) == "CONFLICT"
          and plan["merged_tree"]["error"] == "fatal: injected repository failure" and plan["merged_tree"]["tree"] is None,
          f"exit {result.returncode}\n{result.stdout}\n{result.stderr}")

    open_unknown = fixture_pull_request(fixture.base_head, mergeable="UNKNOWN")
    unknown_reads = review_plan_module.branch_conflict_check.GITHUB_UNKNOWN_READS

    def read_again(mergeable, head=fixture.base_head, base_branch="main"):
        return 0, json.dumps({"mergeable": mergeable, "headRefOid": head, "baseRefName": base_branch})
    for case, answers, expected_result, expected_reads in (
            ("UNKNOWN, then MERGEABLE, gets CLEAN", [read_again("MERGEABLE")], "CLEAN", 2),
            ("UNKNOWN that stays UNKNOWN gets UNKNOWN after github_mergeable's reads",
             [read_again("UNKNOWN")] * unknown_reads, "UNKNOWN", unknown_reads),
            ("UNKNOWN, then a failing gh, gets UNREADABLE", [(1, "")], "UNREADABLE", 2),
            ("UNKNOWN, then CONFLICTING after a retarget to another base, gets UNREADABLE, "
             "since GitHub's answer about that base is not main's",
             [read_again("CONFLICTING", base_branch="topic-base")], "UNREADABLE", 2),
            ("UNKNOWN, then MERGEABLE for a newer head, gets UNREADABLE, "
             "since the answer is about a head the plan does not review",
             [read_again("MERGEABLE", head="f" * 40)], "UNREADABLE", 2)):
        remaining = list(answers)
        reads_again, sleeps = [], []

        def read_mergeable_again(_command):
            reads_again.append(1)
            return remaining.pop(0)
        merged_tree = review_plan_module.merged_tree_against_origin_main(
            fixture.repository, open_unknown, read_mergeable_again, sleep=sleeps.append)
        check("an open pull request git merges cleanly whose first read is " + case,
              merged_tree[result_field] == expected_result and len(reads_again) + 1 == expected_reads
              and len(sleeps) == expected_reads - 1, f"{merged_tree} reads again {len(reads_again)} sleeps {sleeps}")

    with unittest.mock.patch.dict(os.environ, fixture.environment):
        read_in_repository = review_plan_module.github_mergeable_reread_runner_bound_to_repository_factory(FIXTURE_GITHUB_REPOSITORY)
        fixture.set_github_response("pull-request.json", fixture_pull_request(fixture.base_head, mergeable="MERGEABLE"))
        status, stdout = read_in_repository(["gh", "pr", "view", str(FIXTURE_PULL_REQUEST_NUMBER), "--json", "mergeable"])
        check("a read of the pull request again gives gh's answer in the plan's repository",
              status == 0 and json.loads(stdout)["mergeable"] == "MERGEABLE", (status, stdout))
        fixture.set_github_response("pull-request.json", stdout="", exit_code=1, stderr="HTTP 502\n")
        check("a read of the pull request again fails when gh fails",
              read_in_repository(["gh", "pr", "view", str(FIXTURE_PULL_REQUEST_NUMBER), "--json", "mergeable"])[0] != 0)


def run_next_line_cases():
    """The NEXT: check and the review-under-way record, run in-process with the list program, the record's
    directory and the plan's computation stood in for."""
    module = review_plan_module
    with tempfile.TemporaryDirectory() as scratch:
        scratch = Path(scratch)
        fake_list = scratch / "fake-list.py"
        assignments = scratch / "assignments.txt"
        record = module.next_review.review_under_way_record_path(assignments, "merge-lane-1")

        def plan_as(lane, number, list_source, compute=None):
            fake_list.write_text(list_source, encoding="utf-8")
            computed = []

            def compute_stand_in(arguments):
                computed.append(arguments.pull_request)
                if compute is not None:
                    return compute(arguments)
                return {"state": "OPEN", "head": "b" * 40}
            arguments = module.build_review_plan_argument_parser().parse_args(
                ["--pull-request", str(number), "--json"])
            errors = io.StringIO()
            with unittest.mock.patch.object(module, "MERGE_LANE_OPEN_PRS_WATCH_AND_REVIEWER_ASSIGN_PROGRAM", fake_list), \
                    unittest.mock.patch.object(module, "compute_pull_request_review_plan", compute_stand_in), \
                    unittest.mock.patch.object(module.next_review, "MERGE_LANE_PULL_REQUEST_REVIEW_ASSIGNMENTS_DEFAULT_FILE",
                                               assignments), \
                    unittest.mock.patch.object(module, "plan_entries_missing_fast_read_command", lambda plan: []), \
                    unittest.mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": lane}), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                exit_code = module.review_plan_of_one_pull_request_print(arguments, number)
            return exit_code, errors.getvalue(), computed

        names_5 = "print('merge-lane-1: 1 open pull request(s)')\nprint('NEXT: PR #5')\n"
        exit_code, errors, computed = plan_as("merge-lane-1", 6, names_5)
        check("a reviewing lane's plan of a pull request its NEXT: line does not name is refused with exit 1, "
              "naming the one it does name and the command",
              exit_code == 1 and computed == [] and "names pull request 5" in errors
              and "--merge-lane-pr-review-assignments-list-for merge-lane-1" in errors, errors)
        exit_code, errors, computed = plan_as("merge-lane-1", 6, "print('NEXT: none')\n")
        check("a plan is refused when the NEXT: line names none",
              exit_code == 1 and "names no pull request" in errors, errors)
        exit_code, errors, computed = plan_as("merge-lane-1", 5, names_5)
        check("a reviewing lane's plan of its NEXT: pull request is computed and recorded as its review under way",
              exit_code == 0 and computed == [5]
              and module.next_review.review_under_way_record_read(record)["pull_request"] == 5, errors)
        record.unlink()
        exit_code, errors, computed = plan_as("merge-lane-1", 5, names_5,
                                              compute=lambda arguments: {"state": "MERGED", "head": "b" * 40})
        check("a merged pull request's plan records no review under way",
              exit_code == 0 and not record.exists(), errors)
        exit_code, errors, computed = plan_as("merge-lane-2", 6, names_5)
        check("an agent-seat that is not a reviewing lane is not checked against a NEXT: line",
              exit_code == 0 and computed == [6] and not record.exists(), errors)
        for name, source, expected in (
                ("exits 1", "import sys\nsys.stderr.write('gh: not logged in\\n')\nsys.exit(1)\n", "exited 1: gh: not logged in"),
                ("prints no NEXT: line", "print('merge-lane-1: 0 open pull request(s)')\n", "no NEXT: line")):
            exit_code, errors, computed = plan_as("merge-lane-1", 6, source)
            check(f"when the list program {name}, the plan is computed without the NEXT: check, and the failure is "
                  f"printed for merge-lane-2",
                  exit_code == 0 and computed == [6] and expected in errors and "Send merge-lane-2" in errors, errors)
        record.unlink()

        def content_refused(arguments):
            raise module.ReviewPlanPullRequestContentRefusal("rule 4 refuses it")
        exit_code, errors, computed = plan_as("merge-lane-1", 5, names_5, compute=content_refused)
        check("a refusal for the pull request's content exits 4 and records no review under way",
              exit_code == module.PULL_REQUEST_CONTENT_REFUSAL_EXIT_STATUS and "rule 4 refuses it" in errors
              and not record.exists(), errors)
        record.mkdir()
        exit_code, errors, computed = plan_as("merge-lane-1", 5, names_5)
        check("a review under way that cannot be recorded refuses the plan with exit 1, naming the record",
              exit_code == 1 and str(record) in errors and "Send merge-lane-2" in errors, errors)


def main():
    start_time = time.monotonic()
    run_unit_cases()
    run_next_line_cases()
    with tempfile.TemporaryDirectory(prefix="pull-request-review-plan-test-") as temporary_directory:
        fixture = ReviewPlanTemporaryRepositoryFixture(Path(temporary_directory))
        run_classification_cases(fixture)
        run_fix_round_cases(fixture)
        run_replaces_line_cases(fixture)
        run_hook_registration_and_delta_boundary_cases(fixture)
        run_agent_text_cases(fixture)
        run_fast_read_command_cases(fixture)
        run_named_cold_read_record_cases(fixture)
        run_repository_and_output_cases(fixture)
        run_refusal_and_call_shape_cases(fixture)
        run_several_pull_requests_cases(fixture)
        run_git_failure_cases(fixture)
        run_architecture_overview_claim_check_cases(fixture)
        run_architecture_overview_checked_against_commit_cases(fixture)
        run_merge_into_main_conflict_check_result_cases(fixture)
    print(f"{len(CHECK_FAILURE_NAMES)} failed; elapsed {time.monotonic() - start_time:.2f}s")
    return 1 if CHECK_FAILURE_NAMES else 0


if __name__ == "__main__":
    sys.exit(main())
