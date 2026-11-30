#!/usr/bin/env python3
"""Cases for pull-request-replaced-by-newer-close-with-linking-comment-and-branch-delete.py, with gh faked: a fake
runner for each check and failure, and one run of the program itself against a stub `gh` on PATH. No case calls
GitHub.

Run: scripts/pull-request-replaced-by-newer-close-with-linking-comment-and-branch-delete-test.py
Exit codes: 0 all passed, 1 any failed.
"""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROGRAM = HERE / "pull-request-replaced-by-newer-close-with-linking-comment-and-branch-delete.py"
SPEC = importlib.util.spec_from_file_location("replaced_close", PROGRAM)
CLOSER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLOSER)

failures = []


def check(name, condition, detail=""):
    if not condition:
        failures.append(name)
        print(f"FAIL  {name}\n{detail}")


def pull_request(number, state="OPEN", created="2026-11-20T10:00:00Z", branch=None, cross=False):
    return {"number": int(number), "title": f"Title of {number}", "state": state, "createdAt": created,
            "url": f"https://github.com/nedsnodes/nedsnodes/pull/{number}", "headRefName": branch or f"branch-{number}",
            "isCrossRepository": cross}


class FakeGh:
    """Answers `gh pr view` from the pull requests given; every other call succeeds unless its first words are
    listed in fail."""

    def __init__(self, *requests, fail=()):
        self.requests = {str(request["number"]): request for request in requests}
        self.fail, self.calls = fail, []

    def __call__(self, arguments):
        self.calls.append(arguments)
        for prefix in self.fail:
            if arguments[:len(prefix)] == list(prefix):
                return subprocess.CompletedProcess(arguments, 1, "", f"gh: {' '.join(prefix)} failed")
        if arguments[:2] == ["pr", "view"]:
            return subprocess.CompletedProcess(arguments, 0, json.dumps(self.requests[arguments[2]]), "")
        return subprocess.CompletedProcess(arguments, 0, "", "")

    def acting_calls(self):
        return [call for call in self.calls if call[:2] != ["pr", "view"]]


def run(fake, *words):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = CLOSER.main(list(words), runner=fake)
    return code, out.getvalue(), err.getvalue()


OLDER = pull_request(5373, created="2026-11-25T10:00:00Z", branch="readme-sync-topic-branch")
NEWER = pull_request(5823, state="MERGED", created="2026-11-29T10:00:00Z")


def test_closes_the_older_with_a_comment_linking_the_newer_and_deletes_its_branch():
    for state in ("MERGED", "OPEN"):
        fake = FakeGh(OLDER, {**NEWER, "state": state})
        code, out, err = run(fake, "https://github.com/nedsnodes/nedsnodes/pull/5373", "5823")
        check(f"a newer pull request {state.lower()} closes the older and deletes its branch",
              code == 0 and fake.acting_calls() == [
                  ["pr", "close", "5373", "--comment",
                   "Closed because [Title of 5823](https://github.com/nedsnodes/nedsnodes/pull/5823) replaces it."],
                  ["api", "-X", "DELETE", "repos/{owner}/{repo}/git/refs/heads/readme-sync-topic-branch"]]
              and out.startswith("DONE: closed pull request 5373"), f"{code} {fake.calls} {out} {err}")


def test_each_refusal_does_nothing_on_github():
    cases = [
        ("the newer closed without merging", FakeGh(OLDER, {**NEWER, "state": "CLOSED"}), ("5373", "5823"),
         "is closed without being merged"),
        ("the newer opened before the older", FakeGh(OLDER, {**NEWER, "createdAt": "2026-11-01T10:00:00Z"}),
         ("5373", "5823"), "5823 was not opened after 5373"),
        ("the newer opened at the same time", FakeGh(OLDER, {**NEWER, "createdAt": OLDER["createdAt"]}),
         ("5373", "5823"), "5823 was not opened after 5373"),
        ("the older already closed", FakeGh({**OLDER, "state": "CLOSED"}, NEWER), ("5373", "5823"),
         "the one to close, is already closed"),
        ("the older already merged", FakeGh({**OLDER, "state": "MERGED"}, NEWER), ("5373", "5823"),
         "the one to close, is already merged"),
        ("the older's branch in another repository", FakeGh({**OLDER, "isCrossRepository": True}, NEWER),
         ("5373", "5823"), "in another repository"),
        ("the same pull request twice", FakeGh(OLDER), ("5373", "5373"), "are both pull request 5373"),
        ("a word that is no pull request", FakeGh(OLDER), ("5373", "the-new-one"), "is not two pull requests"),
        ("a link to an issue, not a pull request", FakeGh(OLDER),
         ("5373", "https://github.com/nedsnodes/nedsnodes/issues/5823"), "is not two pull requests"),
    ]
    for name, fake, words, refusal in cases:
        code, out, err = run(fake, *words)
        check(f"refused, doing nothing: {name}",
              code == 2 and err.startswith("REFUSED:") and refusal in err and not fake.acting_calls() and not out,
              f"{code} {fake.calls} {out} {err}")
    code, out, err = run(FakeGh(OLDER), "5373")
    check("one pull request alone is refused as usage", code == 2 and "is not two pull requests" in err, err)
    fake = FakeGh(OLDER)
    code, out, err = run(fake, "--help")
    check("--help prints the usage and calls no gh", code == 0 and "Usage:" in out and not fake.calls, f"{code} {out}")


def test_a_failed_gh_call_is_reported_with_what_it_left_done():
    fake = FakeGh(OLDER, NEWER, fail=[("pr", "view", "5823")])
    code, out, err = run(fake, "5373", "5823")
    check("a failed read stops before anything is closed",
          code == 1 and err.startswith("FAILED: `gh pr view 5823") and "nothing has been closed or deleted" in err
          and "gh: pr view 5823 failed" in err and not fake.acting_calls(), f"{code} {fake.calls} {err}")
    fake = FakeGh(OLDER, NEWER, fail=[("pr", "close")])
    code, out, err = run(fake, "5373", "5823")
    check("a failed close deletes no branch",
          code == 1 and "while closing pull request 5373" in err and "nothing has been closed or deleted" in err
          and fake.acting_calls() == [fake.acting_calls()[0]] and fake.acting_calls()[0][:2] == ["pr", "close"],
          f"{code} {fake.calls} {err}")
    fake = FakeGh(OLDER, NEWER, fail=[("api",)])
    code, out, err = run(fake, "5373", "5823")
    check("a failed branch delete says the pull request is closed and gives the delete command",
          code == 1 and "pull request 5373 is closed with its comment linking pull request 5823, but deleting its "
                        "branch readme-sync-topic-branch" in err
          and "Do not run this program again" in err
          and "`gh api -X DELETE repos/{owner}/{repo}/git/refs/heads/readme-sync-topic-branch`" in err,
          f"{code} {fake.calls} {err}")

    def gone(arguments):
        if arguments[:1] == ["api"]:
            return subprocess.CompletedProcess(arguments, 1, "", "gh: Reference does not exist (HTTP 422)")
        return FakeGh(OLDER, NEWER)(arguments)
    code, out, err = run(gone, "5373", "5823")
    check("a branch GitHub already deleted on close counts as deleted", code == 0 and out.startswith("DONE:"),
          f"{code} {out} {err}")
    fake = FakeGh(OLDER, NEWER)
    fake.requests["5823"] = "not json"
    original = fake.__call__

    def garbled(arguments):
        result = original(arguments)
        if arguments[:3] == ["pr", "view", "5823"]:
            return subprocess.CompletedProcess(arguments, 0, "<html>rate limited</html>", "")
        return result
    code, out, err = run(garbled, "5373", "5823")
    check("a read that prints no JSON is reported as failed, before anything is closed",
          code == 1 and "no JSON" in err and "rate limited" in err
          and not [call for call in fake.calls if call[:2] != ["pr", "view"]], f"{code} {err}")


def test_the_program_runs_against_a_stub_gh_on_path():
    with tempfile.TemporaryDirectory() as directory:
        stub_dir = Path(directory)
        log = stub_dir / "calls.log"
        answers = {"5373": OLDER, "5823": NEWER}
        stub = stub_dir / "gh"
        stub.write_text(f"""#!{sys.executable}
import json, sys
answers = {json.dumps(answers)!r}
with open({str(log)!r}, "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["pr", "view"]:
    print(json.dumps(json.loads(answers)[sys.argv[3]]))
""")
        stub.chmod(0o755)
        environment = {**os.environ, "PATH": f"{stub_dir}{os.pathsep}{os.environ['PATH']}"}
        result = subprocess.run([sys.executable, str(PROGRAM), "5373", "5823"], capture_output=True, text=True,
                                env=environment)
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        check("the program closes and deletes through the gh on PATH",
              result.returncode == 0 and "DONE:" in result.stdout
              and [call[:2] for call in calls] == [["pr", "view"], ["pr", "view"], ["pr", "close"], ["api", "-X"]],
              f"{result} {calls}")


def main():
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            function()
    if failures:
        print(f"{len(failures)} failed: {', '.join(failures)}")
        return 1
    print("all passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
