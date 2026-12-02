#!/usr/bin/env python3
"""Tests for merge-lane-pull-request-reviewer-review-post-and-read-back.py.

Runs the program with HOME set to a scratch directory holding a mac-claude
token file and a ned-review-merge token file, and a stand-in gh first on PATH,
so no case reaches GitHub. The
stand-in gh logs each call, with the GH_TOKEN it was given and its standard
input, answers the author lookup with FAKE_GH_AUTHOR, answers the pull
request's files with FAKE_GH_FILES or one page holding scripts/thing.py with
new-side lines 1 to 4 in its diff, answers the post with
review id 42, and answers the read-back with the event's state and the posted
commit unless FAKE_GH_READ_BACK_STATE or FAKE_GH_READ_BACK_COMMIT replaces
one. FAKE_GH_POST_REPLY and FAKE_GH_READ_BACK_REPLY replace the whole reply
to the post or the read-back. FAKE_GH_FAILS names the call that fails:
author, files, post or read-back. FAKE_GH_KILLED names the call whose gh prints its
usual reply and is then killed by a signal. FAKE_GH_HANGS names the call whose gh
writes its pid to gh-hanging and sleeps, for a case that signals the program then.
The reads scripts/merge-gate.sh makes when the program asks it to count new activity
are answered with FAKE_GH_GATE_REVIEWS, FAKE_GH_GATE_INLINE and FAKE_GH_GATE_ISSUE, each
an empty page unless given, and are named gate-reviews, gate-inline and gate-issue for
FAKE_GH_FAILS. The read of the pull request's reviews for earlier Codex grades,
named earlier-reviews, and its read for reviews a rerun need not post again are answered
with FAKE_GH_EARLIER_REVIEWS, one empty page unless given. A run's second post gets review
id 43; it and its read-back are named second-post and second-read-back.

The round-trip cases load the fix-round program, which reads blocking findings,
and hand its blocking_findings the posted body and comments in place of what
its gh would read from GitHub; and load the follow-up program, which reads
non-blocking findings, with a gh that answers with the posted reviews.

Run: python3 scripts/merge-lane-pull-request-reviewer-review-post-and-read-back-test.py
"""

import ast
import contextlib
import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import importlib.util
import time
from pathlib import Path

PROGRAM = Path(__file__).with_name("merge-lane-pull-request-reviewer-review-post-and-read-back.py")
HEAD = "0123456789abcdef0123456789abcdef01234567"
CLEAN_CODEX_RUN = ((HEAD, 0, "<!-- provenance -->\nNo findings.\n"),)
TOKEN = "stand-in-mac-claude-token-value"
MERGE_TOKEN = "stand-in-ned-review-merge-token-value"
# Stands in for the session's own GH_TOKEN, so that no real credential reaches a stand-in or a failing check.
CALLER_GH_TOKEN = "stand-in-caller-session-gh-token-value"
FIX_ROUND_PROGRAM = Path(__file__).with_name(
    "pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-"
    "answered-check.py")
MARKS_CHECK_PROGRAM = Path(__file__).with_name("merge-gate-approval-or-changes-request-review-has-review-posting-program-marks-check.py")
FOLLOW_UP_PROGRAM = Path(__file__).with_name(
    "pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py")
FAKE_GH = """#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path
state = Path(os.environ["FAKE_GH_STATE"])
arguments = sys.argv[1:]
stdin = sys.stdin.read() if "--input" in arguments else ""
with open(state / "calls.jsonl", "a") as log:
    log.write(json.dumps({"arguments": arguments, "token": os.environ.get("GH_TOKEN"),
                          "stdin": stdin}) + "\\n")
path = next(argument for argument in arguments if argument.startswith("repos/"))
call = ("post" if "POST" in arguments else "earlier-reviews" if "/reviews?" in path
        else "read-back" if "/reviews/" in path
        else "files" if "/files" in path else "gate-reviews" if path.endswith("/reviews")
        else "gate-issue" if path.endswith("/comments") and "/issues/" in path
        else "gate-inline" if path.endswith("/comments") else "author")
earlier_posts = [entry for entry in map(json.loads, (state / "calls.jsonl").read_text().splitlines()[:-1])
                 if "POST" in entry["arguments"]]
second = call == "post" and earlier_posts or call == "read-back" and len(earlier_posts) > 1
if second:
    call = "second-" + call
if os.environ.get("FAKE_GH_HANGS") == call:
    (state / "gh-hanging").write_text(str(os.getpid()))
    time.sleep(60)
if os.environ.get("FAKE_GH_FAILS") == call:
    print("gh: HTTP 502: Bad Gateway", file=sys.stderr)
    sys.exit(1)
if call == "earlier-reviews":
    print(os.environ.get("FAKE_GH_EARLIER_REVIEWS", "[[]]"))
elif call.startswith("gate-"):
    print(os.environ.get("FAKE_GH_" + call.upper().replace("-", "_"), "[]"))
elif call == "author":
    print(json.dumps({"user": {"login": os.environ.get("FAKE_GH_AUTHOR", "an author")}}))
elif call == "files":
    print(os.environ.get("FAKE_GH_FILES", json.dumps(
        [[{"filename": "scripts/thing.py", "patch": "@@ -1,2 +1,4 @@\\n a\\n+b\\n+c\\n d"}]])))
elif call.endswith("post"):
    (state / "posted.json").write_text(stdin)
    print(os.environ.get("FAKE_GH_POST_REPLY", json.dumps({"id": 43 if second else 42})))
elif "FAKE_GH_READ_BACK_REPLY" in os.environ:
    print(os.environ["FAKE_GH_READ_BACK_REPLY"])
else:
    posted = json.loads((state / "posted.json").read_text())
    states = {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED", "COMMENT": "COMMENTED"}
    print(json.dumps({"id": 43 if second else 42,
                      "state": os.environ.get("FAKE_GH_READ_BACK_STATE", states[posted["event"]]),
                      "commit_id": os.environ.get("FAKE_GH_READ_BACK_COMMIT", posted["commit_id"])}))
if os.environ.get("FAKE_GH_KILLED") == call:
    sys.stdout.flush()
    os.kill(os.getpid(), signal.SIGTERM)
"""

failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("      " + str(detail).replace("\n", "\n      "))


class Run:
    def __init__(self, completed, calls, posted):
        self.code = completed.returncode
        self.stdout, self.stderr = completed.stdout, completed.stderr
        self.calls, self.posted = calls, posted
        # What each post sent, and the token it was sent with.
        self.posts = [(call["token"], json.loads(call["stdin"])) for call in calls if "POST" in call["arguments"]]
        self.detail = (f"exit {self.code}\nstdout: {self.stdout}\nstderr: {self.stderr}"
                       f"\ncalls: {calls}")


def running(pid):
    """Whether pid is a live process, not gone and not a zombie."""
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return False
    return "\nState:\tZ" not in status


def run_program(scratch, review_text, token=TOKEN, arguments=("--pull-request", "7", "--head-commit", HEAD),
                interrupt=None, merge_token=MERGE_TOKEN, codex_runs=None, review_plan=None, findings_record_match=None,
                review_text_written_by_review_plan=None, review_plan_program_missing=False, **fake_gh_environment):
    """Run the program; with interrupt, a signal, send it once the stand-in gh is hanging. For merge-lane-2's
    review, codex_runs lists the (head, exit code, report text or None) Codex run records it finds, by
    default one clean run on HEAD, and review_plan is the (exit code, stdout, stderr) of a stand-in review
    plan program, which by default fails, so that a case that should not read the plan shows it;
    findings_record_match maps the subcommands match and add of a stand-in findings record program to the
    (exit code, stdout, stderr) each gives, and each one not given fails, and the subcommand that
    FAKE_FINDINGS_RECORD_HANGS names hangs as FAKE_GH_HANGS's call does; review_text_written_by_review_plan
    replaces the review file's text while the stand-in review plan program runs, and review_plan_program_missing
    names a review plan program path that does not exist; run.match_calls lists the (arguments, standard input
    as JSON) of each of its runs."""
    case = Path(tempfile.mkdtemp(dir=scratch))
    home, state, fake_gh_directory = case / "home", case / "state", case / "fake-gh"
    for directory in (home, state, fake_gh_directory):
        directory.mkdir()
    if token is not None:
        (home / ".config" / "nedsnodes").mkdir(parents=True)
        (home / ".config" / "nedsnodes" / "mac-claude.token").write_text(token + "\n")
    if merge_token is not None:
        (home / ".config" / "nedsnodes").mkdir(parents=True, exist_ok=True)
        (home / ".config" / "nedsnodes" / "ned-review-merge.token").write_text(merge_token + "\n")
    (fake_gh_directory / "gh").write_text(FAKE_GH)
    (fake_gh_directory / "gh").chmod(0o755)
    review_file = case / "review-to-post.txt"
    if review_text is not None:
        review_file.write_text(review_text)
    if "ned-review-merge" in arguments:
        plan_program = case / ("no-such-plan.py" if review_plan_program_missing else "stand-in-review-plan.py")
        plan_exit, plan_stdout, plan_stderr = review_plan or (9, "", "the stand-in plan was not expected to run")
        if not review_plan_program_missing:
            plan_program.write_text(("" if review_text_written_by_review_plan is None else
                                     f"from pathlib import Path\n"
                                     f"Path({str(review_file)!r}).write_text({review_text_written_by_review_plan!r})\n")
                                    + f"import os\nfrom pathlib import Path\n"
                                    f"Path({str(case / 'plan-gh-token')!r}).write_text(os.environ.get('GH_TOKEN', ''))\n"
                                    + f"import sys\nsys.stdout.write({plan_stdout!r})\nsys.stderr.write({plan_stderr!r})\n"
                                    f"sys.exit({plan_exit})\n")
        match_program = case / "stand-in-findings-record-match.py"
        replies = {"match": (9, "", "the stand-in findings record program's match was not expected to run"),
                   "add": (9, "", "the stand-in findings record program's add was not expected to run"),
                   **(findings_record_match or {})}
        match_program.write_text(
            f"import json, os, sys, time\nwith open({str(case / 'match-calls.jsonl')!r}, 'a') as log:\n"
            f"    given = sys.stdin.read()\n"
            f"    log.write(json.dumps([sys.argv[1:], json.loads(given) if given else None]) + '\\n')\n"
            f"if os.environ.get('FAKE_FINDINGS_RECORD_HANGS') == sys.argv[1]:\n"
            f"    open(os.path.join(os.environ['FAKE_GH_STATE'], 'gh-hanging'), 'w').write(str(os.getpid()))\n"
            f"    time.sleep(60)\n"
            f"code, out, err = {replies!r}[sys.argv[1]]\n"
            f"sys.stdout.write(out)\nsys.stderr.write(err)\nsys.exit(code)\n")
        arguments = (*arguments, "--merge-lane-worktrees-and-outputs-directory", str(case / "helpers"),
                     "--pull-request-review-plan-program", str(plan_program),
                     "--findings-record-codex-finding-match-program", str(match_program))
        for index, (run_head, exit_code, report) in enumerate(
                CLEAN_CODEX_RUN if codex_runs is None else codex_runs):
            outputs = case / "helpers" / "cx" / f"pr7-base{index}"
            outputs.mkdir(parents=True)
            if report is not None:
                (outputs / "codex-code-review-report.md").write_text(report)
            (outputs / "codex-review-run-record.json").write_text(json.dumps({
                "pull_request": 7, "head_commit": run_head, "base_commit": f"base{index}",
                "exit_code": exit_code, "report_file": str(outputs / "codex-code-review-report.md")}))
    process = subprocess.Popen(
        [sys.executable, str(PROGRAM), *arguments, str(review_file)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        env={**os.environ, "GH_TOKEN": CALLER_GH_TOKEN, "HOME": str(home), "FAKE_GH_STATE": str(state),
             "PATH": f"{fake_gh_directory}{os.pathsep}{os.environ.get('PATH', '')}",
             "GIT_AUTHOR_NAME": "merge-lane-2", **fake_gh_environment})
    hanging = state / "gh-hanging"
    if interrupt is not None:
        deadline = time.monotonic() + 20
        while not (hanging.exists() and hanging.read_text()) and time.monotonic() < deadline:
            time.sleep(0.05)
        process.send_signal(interrupt)
    try:
        stdout, stderr = process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        stderr += "\n(the program was still running 30 s after the signal)"
    completed = subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)
    calls_file = state / "calls.jsonl"
    calls = ([json.loads(line) for line in calls_file.read_text().splitlines()]
             if calls_file.exists() else [])
    posted_file = state / "posted.json"
    posted = json.loads(posted_file.read_text()) if posted_file.exists() else None
    run = Run(completed, calls, posted)
    match_calls_file = case / "match-calls.jsonl"
    run.match_calls = ([json.loads(line) for line in match_calls_file.read_text().splitlines()]
                       if match_calls_file.exists() else [])
    plan_token_file = case / "plan-gh-token"
    run.plan_gh_token = plan_token_file.read_text() if plan_token_file.exists() else None
    time.sleep(0.2 if interrupt is not None else 0)
    run.gh_left_running = hanging.exists() and running(int(hanging.read_text()))
    return run


def review(verdict, body="The review body.", comments=None):
    return json.dumps({"verdict": verdict, "body": body, "comments": comments or []})


def finding(line, category, body=None):
    return {"path": "scripts/thing.py", "line": line, "body": body or f"Finding on line {line}.",
            "finding_category": category}


def nit(line, body=None, value=True, category="fix-later"):
    return {**finding(line, category, body), "nit": value}


def dropped(line, body=None, value=True):
    return {"path": "scripts/thing.py", "line": line, "body": body or f"Finding on line {line}.", "dropped": value}


MERGE_LANE_ARGUMENTS = ("--pull-request", "7", "--head-commit", HEAD,
                        "--github-account", "ned-review-merge")


def load_fix_round_program():
    spec = importlib.util.spec_from_file_location("fix_round_program", FIX_ROUND_PROGRAM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fix_round_blocking_findings(fix_round, posted_reviews, logins=None):
    """Run the fix-round program's blocking_findings on posted reviews, the first the anchor and
    each posted by the account logins names at its place, merge-lane-2's by default; return its
    findings, or the text of its refusal."""
    logins = logins or ["ned-review-merge"] * len(posted_reviews)
    reviews = [{"id": index + 1, "html_url": f"review-{index + 1}", "body": posted["body"],
                "user": {"login": login}}
               for index, (posted, login) in enumerate(zip(posted_reviews, logins))]
    comments_by_id = {review["id"]: posted["comments"]
                      for review, posted in zip(reviews, posted_reviews)}
    fix_round.gh_json_lines = lambda arguments: comments_by_id[
        int(next(argument for argument in arguments if "/reviews/" in argument).split("/")[-2])]
    try:
        return fix_round.blocking_findings(7, reviews[0], reviews)
    except fix_round.Refused as refusal:
        return str(refusal)


def load_posting_program():
    spec = importlib.util.spec_from_file_location("posting_program", PROGRAM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def follow_up_block_from_posted_reviews(posted_reviews):
    """Run the follow-up program's print-follow-up-request-block-from-merge-lane-2-reviews on posted
    merge-lane-2 reviews, its gh answering with them as GitHub would; return (exit code, stdout, stderr)."""
    spec = importlib.util.spec_from_file_location("follow_up_program", FOLLOW_UP_PROGRAM)
    follow_up = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(follow_up)
    reviews, comments = [], []
    for review_id, posted in enumerate(posted_reviews, 1):
        reviews.append({"id": review_id, "user": {"login": "ned-review-merge"},
                        "state": {"APPROVE": "APPROVED"}.get(posted["event"], "CHANGES_REQUESTED"),
                        "body": posted["body"]})
        comments += [{**comment, "id": len(comments) + index, "pull_request_review_id": review_id,
                      "user": {"login": "ned-review-merge"}}
                     for index, comment in enumerate(posted["comments"])]
    follow_up.gh = lambda arguments: json.dumps(
        [reviews] if any(argument.endswith("/reviews?per_page=100") for argument in arguments) else [comments])
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = follow_up.main(["7", "print-follow-up-request-block-from-merge-lane-2-reviews"])
    return code, out.getvalue(), err.getvalue()


def merge_lane_review_page(review_id, state, submitted_at):
    return {"id": review_id, "state": state, "user": {"login": "ned-review-merge"},
            "commit_id": HEAD, "submitted_at": submitted_at}


def codex_finding_id(priority, text):
    return hashlib.sha256(f"{priority}\0{text}".encode("utf-8")).hexdigest()[:12]


FACT_LINES = ("- `#defect_already_on_main` `no`\n- `#pull_request_triggers_the_defect` `yes`\n"
              "- `#false_report_of_success_on_failure` `no`\n- `#defect_evidence` `judged from the code only`")
OLDER_LABEL_FACT_LINES = ("- `Main has it:` `no`\n- `This pull request makes it happen:` `yes`\n"
                          "- `Reports success on failure:` `no`\n- `Shown by:` `judged from the code only`")


def finding_fact_line_count_cases(scratch):
    whole = {"path": "scripts/thing.py", "line": 2, "body": f"A finding.\n\n{FACT_LINES}"}
    short = {"path": "scripts/thing.py", "line": 3,
             "body": "Another finding.\nMain has it: no\nThis pull request makes it happen: yes\n"
                     "Reports success on failure: no\nShown by is missing."}
    result = run_program(scratch, review("APPROVE", comments=[whole, short]))
    check("the success line counts the Claude reviewer's comments that lack a fact line, reading labels "
          "with or without list and code marks, and names each with the labels it lacks",
          result.code == 0 and "; 1 of 2 finding(s) lack an answered fact line: "
          "scripts/thing.py:3 lacks '#defect_evidence'" in result.stdout, result.detail)
    bare = {"path": "scripts/thing.py", "line": 4,
            "body": OLDER_LABEL_FACT_LINES.replace("- `Shown by:` `judged from the code only`", "- `Shown by:`")}
    other_marks = {"path": "scripts/thing.py", "line": 5, "body": (
        "A finding.\n+ **Main has it**: no\n1. This pull request makes it happen: yes\n"
        "2) `Reports success on failure`: no\n+ __Shown by:__ judged from the code only")}
    result = run_program(scratch, review("APPROVE", comments=[bare, other_marks]))
    check("an older label with no answer counts as lacking, and a + or numbered list mark or a colon outside "
          "an older label's marks still counts as a fact line",
          result.code == 0 and "; 1 of 2 finding(s) lack an answered fact line: "
          "scripts/thing.py:4 lacks '#defect_evidence'" in result.stdout, result.detail)
    bare_hashtag = {"path": "scripts/thing.py", "line": 4, "body": FACT_LINES.replace(
        "- `#defect_evidence` `judged from the code only`", "- `#defect_evidence`")}
    unmarked = {"path": "scripts/thing.py", "line": 5, "body": (
        "A finding.\n#defect_already_on_main no\n#pull_request_triggers_the_defect yes\n"
        "#false_report_of_success_on_failure no\n#defect_evidence_shown judged from the code only")}
    result = run_program(scratch, review("APPROVE", comments=[bare_hashtag, unmarked]))
    check("a hashtag line with no answer counts as lacking, a hashtag needs no list or code marks, and a "
          "longer hashtag that starts with one of the four is not that hashtag's line",
          result.code == 0 and "; 2 of 2 finding(s) lack an answered fact line: "
          "scripts/thing.py:4 lacks '#defect_evidence' | scripts/thing.py:5 lacks '#defect_evidence'"
          in result.stdout, result.detail)
    closed = {"path": "scripts/thing.py", "line": 4, "body": (
        "A finding.\n#defect_already_on_main# no\n- `#pull_request_triggers_the_defect#` `yes`\n"
        "#false_report_of_success_on_failure# no\n#defect_evidence# judged from the code only")}
    closed_bare = {"path": "scripts/thing.py", "line": 5, "body": closed["body"].replace(
        "#defect_evidence# judged from the code only", "#defect_evidence#")}
    result = run_program(scratch, review("APPROVE", comments=[closed, closed_bare]))
    check("a hashtag line with the closing # counts as that hashtag's line, and one whose only text after the "
          "hashtag is its closing # counts as lacking",
          result.code == 0 and "; 1 of 2 finding(s) lack an answered fact line: "
          "scripts/thing.py:5 lacks '#defect_evidence'" in result.stdout, result.detail)
    older = {"path": "scripts/thing.py", "line": 6, "body": f"A finding.\n\n{OLDER_LABEL_FACT_LINES}"}
    older_short = {"path": "scripts/thing.py", "line": 7, "body": OLDER_LABEL_FACT_LINES.replace(
        "- `Main has it:` `no`\n", "")}
    mixed = {"path": "scripts/thing.py", "line": 8, "body": (
        "A finding.\nMain has it: no\n#pull_request_triggers_the_defect yes\n"
        "Reports success on failure: no\n#defect_evidence reproduction")}
    result = run_program(scratch, review("APPROVE", comments=[older, older_short, mixed]))
    check("a line starting with the older label a hashtag replaced counts as that hashtag's line, also beside "
          "hashtag lines in one finding, and a finding missing one older label is named with that label's hashtag",
          result.code == 0 and "; 1 of 3 finding(s) lack an answered fact line: "
          "scripts/thing.py:7 lacks '#defect_already_on_main'" in result.stdout
          and "scripts/thing.py:8" not in result.stdout, result.detail)
    result = run_program(scratch, review("APPROVE", comments=[whole]))
    check("a review whose findings all have their fact lines names none",
          result.code == 0 and "; 0 of 1 finding(s) lack an answered fact line" in result.stdout
          and "lacks" not in result.stdout, result.detail)
    result = run_program(scratch, review("APPROVE"))
    check("a review with no findings says nothing of fact lines", result.code == 0
          and "fact line" not in result.stdout, result.detail)
    first, second = "With lines \u2014 scripts/thing.py:2-2", "Without lines \u2014 scripts/thing.py:3-3"
    indented = "\n".join("  " + line for line in FACT_LINES.splitlines())
    report = (f"<!-- provenance -->\n\n- [Codex priority P2 (P0 highest)] {first}\n  Body.\n{indented}\n\n"
              f"- [Codex priority P3 (P0 highest)] {second}\n  Body with only\n  Shown by: reproduction\n")
    grades = [{"finding": codex_finding_id("P2", first), "grade": "does-not-hold", "reason": "Unreachable."},
              {"finding": codex_finding_id("P3", second), "grade": "does-not-hold", "reason": "Unreachable."}]
    result = run_program(scratch, json.dumps({"verdict": "APPROVE", "body": "The review body.", "comments": [
        finding(2, "fix-later", "merge-lane-2's own restatement, without fact lines.")],
        "merge_lane_codex_review_finding_grades": grades}),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, report),))
    check("merge-lane-2's verdict review counts the Codex findings that lack a fact line, each finding's text "
          "running to the next heading, and not merge-lane-2's own comments",
          result.code == 0 and "; 1 of 2 Codex finding(s) lack an answered fact line: "
          f"{codex_finding_id('P3', second)} lacks '#defect_already_on_main', '#pull_request_triggers_the_defect', "
          "'#false_report_of_success_on_failure'" in result.stdout, result.detail)
    report = (f"<!-- provenance -->\n\n- [Codex priority P2 (P0 highest)] {first}\n  Body.\n{indented}\n\n"
              f"- [Codex priority P2 (P0 highest)] {first}\n  The same heading, without lines.\n")
    result = run_program(scratch, json.dumps({"verdict": "APPROVE", "body": "The review body.", "comments": [
        finding(2, "fix-later", "merge-lane-2's own restatement, without fact lines.")],
        "merge_lane_codex_review_finding_grades": grades[:1]}),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, report),))
    check("two Codex entries with the same priority and heading are counted apart, though they share an id",
          result.code == 0 and "; 1 of 2 Codex finding(s) lack an answered fact line" in result.stdout,
          result.detail)
    result = run_program(scratch, json.dumps({"verdict": "APPROVE", "body": "The review body.", "comments": [
        finding(2, "fix-later", "merge-lane-2's own restatement, without fact lines.")],
        "merge_lane_codex_review_finding_grades": grades[:1]}),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 75, report),))
    check("a Codex run whose review is valid but after which a process Codex left survived, exit 75, has its "
          "findings read as a run that exited 0",
          result.code == 0 and "; 1 of 2 Codex finding(s) lack an answered fact line" in result.stdout,
          result.detail)
    earlier = f"<!-- provenance -->\n\n- [Codex priority P2 (P0 highest)] {first}\n  The earlier run, without lines.\n"
    later = f"<!-- provenance -->\n\n- [Codex priority P2 (P0 highest)] {first}\n  Body.\n{indented}\n"
    result = run_program(scratch, json.dumps({"verdict": "APPROVE", "body": "The review body.", "comments": [
        finding(2, "fix-later", "merge-lane-2's own restatement, without fact lines.")],
        "merge_lane_codex_review_finding_grades": grades[:1]}),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, earlier), (HEAD, 0, later)))
    check("two Codex runs on one commit that report the same finding are both counted, the later run not "
          "replacing the earlier run's entry",
          result.code == 0 and "; 1 of 2 Codex finding(s) lack an answered fact line: "
          f"{codex_finding_id('P2', first)} lacks '#defect_already_on_main'" in result.stdout, result.detail)


def findings_record_cases(scratch):
    on_main, on_pull_request = "Delete only captures — scripts/thing.py:2-2", "New bug — scripts/thing.py:3-3"
    main_lines = FACT_LINES.replace("`#defect_already_on_main` `no`", "`#defect_already_on_main` `yes`").replace(
        "`#pull_request_triggers_the_defect` `yes`", "`#pull_request_triggers_the_defect` `no`")
    indent = "\n".join("  " + line for line in main_lines.splitlines())
    report = (f"<!-- provenance -->\n\n- [Codex priority P1 (P0 highest)] {on_main}\n  Body.\n{indent}\n\n"
              f"- [Codex priority P2 (P0 highest)] {on_pull_request}\n  Body.\n"
              + "\n".join("  " + line for line in FACT_LINES.splitlines()) + "\n")
    main_id, pull_request_id = codex_finding_id("P1", on_main), codex_finding_id("P2", on_pull_request)
    row = {"record_id": 17, "state": "decided-not-worth-fixing", "grade": "fix-later",
           "decision": "the captures directory holds only captures"}
    pull_request_grade = {"finding": pull_request_id, "grade": "does-not-hold", "reason": "Unreachable."}
    main_grade = {"finding": main_id, "grade": "fix-later"}
    main_comment = finding(2, "fix-later", f"Delete only captures (Codex finding {main_id})")

    def file(grades, comments=()):
        return json.dumps({"verdict": "APPROVE", "body": "The review body.", "comments": list(comments),
                           "merge_lane_codex_review_finding_grades": grades})

    def posting(review_file, **replies):
        return run_program(scratch, review_file, arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, report),),
                           findings_record_match=replies)

    same = (0, json.dumps({main_id: {"answer": "SAME", "record": row, "possible_regression": False}}), "")
    result = posting(file([pull_request_grade]), match=same)
    sent = result.match_calls[0] if result.match_calls else None
    check("only a Codex finding that says main has it goes to the findings record program's match, with its "
          "text and no grade", sent is not None
          and sent[0] == ["match", "--pull-request", "7", "--head-commit", HEAD]
          and [entry["finding_id"] for entry in sent[1]] == [main_id]
          and sent[1][0]["heading"] == on_main and sent[1][0]["text"].startswith("- [Codex priority P1")
          and "grade" not in sent[1][0], result.detail)
    check("a Codex finding the findings record already holds needs no grade and is not added, and the posted body "
          "quotes its row's state, grade and decision",
          result.code == 0 and len(result.match_calls) == 1 and f"- {main_id}: the same defect as findings record "
          "row 17, state decided-not-worth-fixing, grade fix-later, decision: the captures directory "
          "holds only captures" in (result.posted or {}).get("body", "")
          and "; findings record: 1 already held, 0 added" in result.stdout, result.detail)

    closed_report = report.replace("`#defect_already_on_main` `yes`", "`#defect_already_on_main#` `yes`")
    result = run_program(scratch, file([pull_request_grade]), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, closed_report),), findings_record_match={"match": same})
    check("a Codex finding whose #defect_already_on_main# line, with the closing #, answers yes also goes to the "
          "findings record program's match", closed_report != report and bool(result.match_calls)
          and [entry["finding_id"] for entry in result.match_calls[0][1]] == [main_id], result.detail)

    both_lines = FACT_LINES.replace("`#defect_already_on_main` `no`", "`#defect_already_on_main` `yes`")
    both_report = (f"<!-- provenance -->\n\n- [Codex priority P1 (P0 highest)] {on_main}\n  Body.\n"
                   + "\n".join("  " + line for line in both_lines.splitlines()) + "\n")
    result = run_program(scratch, file([]), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, both_report),),
                         findings_record_match={"match": same})
    check("a Codex finding the findings record already holds that also says this pull request makes it happen "
          "still needs a grade, so nothing is posted without one",
          result.code == 2 and result.posted is None and main_id in result.stderr and "have no grade" in result.stderr
          and [call[0][0] for call in result.match_calls] == ["match"], result.detail)
    result = run_program(scratch, file([main_grade], [main_comment]), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, both_report),), findings_record_match={"match": same})
    check("graded, such a finding posts with its own grade and is not added again",
          result.code == 0 and f"- {main_id} (P1): fix-later" in (result.posted or {}).get("body", "")
          and [call[0][0] for call in result.match_calls] == ["match"], result.detail)
    fixed_same = (0, json.dumps({main_id: {"answer": "SAME", "record": {**row, "state": "fixed"},
                                           "possible_regression": True}}), "")
    row_line = (f"- {main_id}: the same defect as findings record row 17, state fixed, decision: the captures "
                f"directory holds only captures; a possible regression, since the row is fixed")
    for answered, answered_report in (("yes", both_report),
                                      ("not checked", both_report.replace(
                                          "`#pull_request_triggers_the_defect` `yes`",
                                          "`#pull_request_triggers_the_defect` `not checked`"))):
        result = run_program(scratch, file([main_grade], [main_comment]), arguments=MERGE_LANE_ARGUMENTS,
                             codex_runs=((HEAD, 0, answered_report),), findings_record_match={"match": fixed_same})
        check(f"the body of a graded finding the findings record holds, which answers {answered} that this pull "
              f"request makes it happen, quotes the row's decision and possible-regression mark, not its grade",
              result.code == 0 and (result.posted or {}).get("body", "").endswith(row_line)
              and "grade fix-later" not in (result.posted or {}).get("body", ""), result.detail)

    unchecked_lines = main_lines.replace("`#pull_request_triggers_the_defect` `no`",
                                         "`#pull_request_triggers_the_defect` `not checked`")
    unchecked_report = (f"<!-- provenance -->\n\n- [Codex priority P1 (P0 highest)] {on_main}\n  Body.\n"
                        + "\n".join("  " + line for line in unchecked_lines.splitlines()) + "\n")
    result = run_program(scratch, file([]), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, unchecked_report),), findings_record_match={"match": same})
    check("a Codex finding the findings record already holds whose entry answers that this pull request makes it "
          "happen `not checked` still needs a grade, so nothing is posted without one",
          result.code == 2 and result.posted is None and main_id in result.stderr and "have no grade" in result.stderr,
          result.detail)
    conflicting_report = report.split("\n\n- [Codex priority P2")[0] + "\n\n" + both_report.split("\n\n", 1)[1]
    result = run_program(scratch, file([]), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, conflicting_report),), findings_record_match={"match": same})
    check("a Codex finding the findings record already holds whose two entries answer that this pull request makes "
          "it happen no and yes still needs a grade, so nothing is posted without one",
          result.code == 2 and result.posted is None and main_id in result.stderr and "have no grade" in result.stderr,
          result.detail)

    fixed = (0, json.dumps({main_id: {"answer": "SAME", "record": {**row, "state": "fixed", "decision": None},
                                      "possible_regression": True}}), "")
    result = posting(file([pull_request_grade]), match=fixed)
    check("a match to a fixed row is reported as a possible regression in the body and the success line",
          result.code == 0 and "state fixed, grade fix-later; a possible regression, since the row is "
          "fixed" in (result.posted or {}).get("body", "")
          and f"possible regression: {main_id} matches fixed row 17" in result.stdout, result.detail)

    new = (0, json.dumps({main_id: {"answer": "NEW", "record_id": None, "state": None}}), "")
    result = posting(file([main_grade, pull_request_grade], [main_comment]), match=new,
                     add=(0, json.dumps({main_id: {"record_id": 18, "possible_miss_of": [9], "state": "new"}}), ""))
    sent = result.match_calls[1] if len(result.match_calls) == 2 else None
    check("once the grades are accepted, a NEW finding goes to add with its grade, and the success line names "
          "the row it was added as and the possible miss",
          result.code == 0 and sent is not None and sent[0][0] == "add"
          and [(entry["finding_id"], entry["grade"]) for entry in sent[1]] == [(main_id, "fix-later")]
          and f"; findings record: 0 already held, 1 added ({main_id} as row 18); possible miss: {main_id} cites "
          "the same line as row(s) 9, logged for review" in result.stdout, result.detail)
    result = posting(file([main_grade, pull_request_grade]), match=new)
    check("a NEW finding whose grade is refused, for lacking its comment, is not added",
          result.code == 2 and result.posted is None and [call[0][0] for call in result.match_calls] == ["match"],
          result.detail)
    result = posting(file([pull_request_grade]), match=new)
    check("a NEW finding with no grade is refused as before, and not added",
          result.code == 2 and result.posted is None and main_id in result.stderr and "have no grade" in result.stderr
          and [call[0][0] for call in result.match_calls] == ["match"], result.detail)
    result = posting(file([{**main_grade, "grade": "does-not-hold", "reason": "Unreachable."}, pull_request_grade]),
                     match=new, add=(0, json.dumps({main_id: {"record_id": 19, "possible_miss_of": [], "state": "new"}}), ""))
    sent = result.match_calls[1][1][0] if len(result.match_calls) == 2 else {}
    check("a does-not-hold grade goes to add with its reason",
          result.code == 0 and sent.get("grade") == "does-not-hold" and sent.get("reason") == "Unreachable.",
          result.detail)

    for subcommand, replies in (("match", {"match": (1, "", "FAILED: the nn-shared-database service did not answer")}),
                                ("add", {"match": new, "add": (1, "", "FAILED: the nn-shared-database service did "
                                                                      "not answer")})):
        result = posting(file([main_grade, pull_request_grade], [main_comment]), **replies)
        check(f"a failing {subcommand} stops the post and passes on what it printed",
              result.code == 2 and result.posted is None and f"{subcommand} exited 1" in result.stderr
              and "FAILED: the nn-shared-database service did not answer" in result.stderr, result.detail)
    for name, replies in (
            ("match answers with text that is not JSON", {"match": (0, "not json", "")}),
            ("match answers other than SAME or NEW", {"match": (0, json.dumps({main_id: {"answer": "MAYBE"}}), "")}),
            ("match answers for another finding", {"match": (0, json.dumps({"0123": {"answer": "NEW"}}), "")}),
            ("match answers SAME without its row",
             {"match": (0, json.dumps({main_id: {"answer": "SAME", "possible_regression": False}}), "")}),
            ("add answers without a row id",
             {"match": new, "add": (0, json.dumps({main_id: {"possible_miss_of": []}}), "")})):
        result = posting(file([main_grade, pull_request_grade], [main_comment]), **replies)
        check(f"the post stops when {name}",
              result.code == 2 and result.posted is None and "printed an answer this program cannot read"
              in result.stderr, result.detail)


def reads_only_earlier_reviews(result):
    """Whether the run's only GitHub call read the pull request's reviews for earlier Codex grades, and nothing
    was posted."""
    return result.posted is None and [call["arguments"][-1] for call in result.calls] == [
        "repos/nedsnodes/nedsnodes/pulls/7/reviews?per_page=100"]


def earlier_review(review_id, body, commit=HEAD, login="ned-review-merge"):
    return {"id": review_id, "commit_id": commit, "user": {"login": login}, "body": body}


def earlier_review_grade_cases(scratch):
    """Round 1 graded a fix-now Codex finding on head H; a description edit settled it, so
    round 2 is on the same head, with the same Codex run, and its APPROVE file grades nothing."""
    text = "Keep the error \u2014 scripts/thing.py:2-2"
    finding_id = codex_finding_id("P1", text)
    runs = ((HEAD, 0, f"<!-- provenance -->\nSummary.\n\n- [P1] {text}\n"),)
    round_one_body = (f"REQUEST_CHANGES\n\nPosted by merge-lane-3.\n\n**Codex findings graded:**\n"
                      f"- {finding_id} (P1): fix-now: {text}")
    approve = json.dumps({"verdict": "APPROVE", "body": "The description edit settles it.", "comments": []})

    def posting(reviews, **environment):
        return run_program(scratch, approve, arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                           FAKE_GH_EARLIER_REVIEWS=json.dumps([reviews]), **environment)
    round_one = [earlier_review(6090833372, round_one_body)]
    result = posting(round_one)
    check("a round-2 APPROVE on the same head that answers neither settled nor still-open for round 1's "
          "fix-now Codex finding is refused, naming the finding and its earlier review",
          result.code == 2 and result.posted is None and "have no answer" in result.stderr
          and f"- {finding_id}: graded in review 6090833372" in result.stderr, result.detail)

    def answered(answer, verdict="APPROVE", comments=()):
        return json.dumps({"verdict": verdict, "body": "Round 2.", "comments": list(comments),
                           "merge_lane_codex_review_earlier_fix_now_finding_answers":
                               [{"finding": finding_id, "answer": answer}]})
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]))
    body = (result.posted or {}).get("body", "")
    check("PR 5314's case: a round-2 APPROVE on the same head, grading nothing and answering settled for round "
          "1's fix-now Codex finding, posts as APPROVE with no comment, and its body lists the finding with "
          "its earlier grade, review and answer",
          result.code == 0 and result.posted is not None and result.posted["event"] == "APPROVE"
          and f"**Codex findings graded:**\n- {finding_id} (P1): fix-now, graded in review 6090833372, "
              f"settled in this round: {text}" in body and not result.posted["comments"], result.detail)
    result = run_program(scratch, answered("still-open"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]))
    check("an APPROVE file that answers still-open for an earlier fix-now finding is refused",
          result.code == 2 and result.posted is None and "has the verdict APPROVE but answers" in result.stderr,
          result.detail)
    result = run_program(scratch, answered("still-open", "REQUEST_CHANGES"), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=runs, FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]))
    check("a REQUEST_CHANGES file that answers still-open with no fix-now comment naming the finding is "
          "refused", result.code == 2 and result.posted is None, result.detail)
    blocking = finding(2, "fix-now", f"Still missing (Codex finding {finding_id}).")
    result = run_program(scratch, answered("still-open", "REQUEST_CHANGES", [blocking]),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]))
    check("a REQUEST_CHANGES file that answers still-open with a fix-now comment naming the finding posts "
          "as REQUEST_CHANGES, and its body keeps the earlier grade and review with the answer",
          result.code == 0 and (result.posted or {}).get("event") == "REQUEST_CHANGES"
          and f"- {finding_id} (P1): fix-now, graded in review 6090833372, still-open in this round: {text}"
          in result.posted["body"], result.detail)
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([[]]))
    check("an answer for a finding no earlier review graded fix-now is refused",
          result.code == 2 and result.posted is None and "Remove each such answer" in result.stderr, result.detail)
    main_lines = FACT_LINES.replace("`#defect_already_on_main` `no`", "`#defect_already_on_main` `yes`")
    on_main_runs = ((HEAD, 0, f"<!-- provenance -->\nSummary.\n\n- [P1] {text}\n"
                     + "\n".join("  " + line for line in main_lines.splitlines()) + "\n"),)
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=on_main_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]),
                         findings_record_match={"match": (0, json.dumps(
                             {finding_id: {"answer": "NEW", "record_id": 17, "state": "new"}}), "")})
    check("a settled finding the findings record matches as NEW, since round 1 added its row at this head, "
          "posts without asking the findings record to add it again",
          result.code == 0 and [call[0][0] for call in result.match_calls] == ["match"], result.detail)
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=on_main_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]),
                         findings_record_match={"match": (0, json.dumps(
                             {finding_id: {"answer": "NEW", "record_id": None, "state": None}}), ""),
                                                "add": (0, json.dumps(
                             {finding_id: {"record_id": 18, "possible_miss_of": [], "state": "new"}}), "")})
    sent = result.match_calls[1] if len(result.match_calls) == 2 else None
    check("a settled finding the findings record matches as NEW with no row, since round 1's report answered "
          "#defect_already_on_main no, goes to add with round 1's grade before the review posts",
          result.code == 0 and result.posted is not None and sent is not None and sent[0][0] == "add"
          and [(entry["finding_id"], entry["grade"]) for entry in sent[1]] == [(finding_id, "fix-now")],
          result.detail)
    result = run_program(scratch, approve, arguments=MERGE_LANE_ARGUMENTS, codex_runs=on_main_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([[]]),
                         findings_record_match={"match": (0, json.dumps(
                             {finding_id: {"answer": "NEW", "record_id": None, "state": None}}), "")})
    check("a NEW finding with no row and no grade in the file or an earlier review is refused before the add",
          result.code == 2 and result.posted is None and "1 Codex finding(s)" in result.stderr
          and [call[0][0] for call in result.match_calls] == ["match"], result.detail)
    does_not_hold_body = round_one_body.replace(": fix-now: ", ": does-not-hold, Unreachable: here: ")
    result = run_program(scratch, approve, arguments=MERGE_LANE_ARGUMENTS, codex_runs=on_main_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([[earlier_review(5, does_not_hold_body)]]),
                         findings_record_match={"match": (0, json.dumps(
                             {finding_id: {"answer": "NEW", "record_id": None, "state": None}}), ""),
                                                "add": (0, json.dumps(
                             {finding_id: {"record_id": 18, "possible_miss_of": [], "state": "new"}}), "")})
    sent = result.match_calls[1] if len(result.match_calls) == 2 else None
    check("a finding an earlier review graded does-not-hold, which the findings record matches as NEW with no row, "
          "goes to add with that review's reason, and the body keeps the reason beside the earlier grade",
          result.code == 0 and sent is not None and sent[0][0] == "add"
          and [(entry["grade"], entry.get("reason")) for entry in sent[1]] == [("does-not-hold", "Unreachable: here")]
          and f"- {finding_id} (P1): does-not-hold, Unreachable: here, graded in review 5: {text}"
          in (result.posted or {}).get("body", ""), result.detail)
    inherited_body = (f"APPROVE\n\n**Codex findings graded:**\n- {finding_id} (P1): does-not-hold, Unreachable: "
                      f"here, graded in review 5: {text}")
    result = run_program(scratch, approve, arguments=MERGE_LANE_ARGUMENTS, codex_runs=on_main_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([[earlier_review(6, inherited_body)]]),
                         findings_record_match={"match": (0, json.dumps(
                             {finding_id: {"answer": "NEW", "record_id": None, "state": None}}), ""),
                                                "add": (0, json.dumps(
                             {finding_id: {"record_id": 18, "possible_miss_of": [], "state": "new"}}), "")})
    sent = result.match_calls[1] if len(result.match_calls) == 2 else None
    check("a does-not-hold grade a later review inherited keeps its reason for the next round's add",
          result.code == 0 and sent is not None
          and [entry.get("reason") for entry in sent[1]] == ["Unreachable: here"], result.detail)
    no_then_yes = ((HEAD, 0, f"<!-- provenance -->\nSummary.\n\n- [P1] {text}\n"
                    + "\n".join("  " + line for line in FACT_LINES.splitlines()) + "\n"),
                   on_main_runs[0])
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=no_then_yes,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]),
                         findings_record_match={"match": (0, json.dumps(
                             {finding_id: {"answer": "NEW", "record_id": None, "state": None}}), ""),
                                                "add": (0, json.dumps(
                             {finding_id: {"record_id": 18, "possible_miss_of": [], "state": "new"}}), "")})
    sent_texts = [entry["text"] for call in result.match_calls for entry in call[1]]
    check("when one report's entry answers #defect_already_on_main no and a later one yes, match and add are "
          "both sent the entry that answers yes",
          result.code == 0 and len(sent_texts) == 2
          and all("`#defect_already_on_main` `yes`" in sent for sent in sent_texts), result.detail)
    record_row = {"record_id": 17, "state": "open", "grade": "fix-later", "decision": None}
    same_lines = main_lines.replace("`#pull_request_triggers_the_defect` `yes`",
                                    "`#pull_request_triggers_the_defect` `no`")
    same_runs = ((HEAD, 0, f"<!-- provenance -->\nSummary.\n\n- [P1] {text}\n"
                  + "\n".join("  " + line for line in same_lines.splitlines()) + "\n"),)
    same_match = {"match": (0, json.dumps({finding_id: {"answer": "SAME", "record_id": 17, "possible_regression": False,
                                                        "record": record_row}}), "")}
    result = run_program(scratch, approve, arguments=MERGE_LANE_ARGUMENTS, codex_runs=same_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]), findings_record_match=same_match)
    check("a finding the findings record already holds still needs an answer when an earlier review on this "
          "commit graded it fix-now",
          result.code == 2 and result.posted is None and "have no answer" in result.stderr, result.detail)
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=same_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]), findings_record_match=same_match)
    body = (result.posted or {}).get("body", "")
    check("a settled answer for an earlier fix-now finding the findings record already holds is accepted, "
          "and the body keeps its row's number and state, with the earlier grade and not the row's",
          result.code == 0 and (result.posted or {}).get("event") == "APPROVE"
          and f"- {finding_id} (P1): fix-now, graded in review 6090833372, settled in this round: {text}\n" in body
          and body.endswith(f"- {finding_id}: the same defect as findings record row 17, state open"), result.detail)
    fixed_row = {**record_row, "state": "fixed", "decision": "Fixed in PR 12."}
    fixed_match = {"match": (0, json.dumps({finding_id: {"answer": "SAME", "record_id": 17, "possible_regression": True,
                                                         "record": fixed_row}}), "")}
    fixed_row_line = (f"- {finding_id}: the same defect as findings record row 17, state fixed, decision: Fixed in "
                      f"PR 12.; a possible regression, since the row is fixed")
    result = run_program(scratch, answered("settled"), arguments=MERGE_LANE_ARGUMENTS, codex_runs=same_runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]), findings_record_match=fixed_match)
    body = (result.posted or {}).get("body", "")
    check("the body of a finding an earlier review graded fix-now, which matches a fixed row, keeps the row's "
          "decision and possible-regression mark, and not the row's grade",
          result.code == 0 and body.endswith(fixed_row_line), result.detail)
    graded_in_file = json.dumps({"verdict": "APPROVE", "body": "Round 2.", "comments": [],
                                 "merge_lane_codex_review_finding_grades":
                                     [{"finding": finding_id, "grade": "does-not-hold", "reason": "Unreachable."}]})
    result = run_program(scratch, graded_in_file, arguments=MERGE_LANE_ARGUMENTS, codex_runs=same_runs,
                         findings_record_match=fixed_match)
    body = (result.posted or {}).get("body", "")
    check("the body of a finding the findings record already holds, which the file grades, lists the file's grade, "
          "and the row's decision and possible-regression mark, and not the row's grade",
          result.code == 0 and f"- {finding_id} (P1): does-not-hold, Unreachable.: {text}\n" in body
          and body.endswith(fixed_row_line), result.detail)
    result = run_program(scratch, answered("settled", "REQUEST_CHANGES", [blocking]),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]))
    check("a settled answer for a finding a fix-now comment in the same file names is refused",
          result.code == 2 and result.posted is None and f"- {finding_id}: named by the comment(s) on "
          f"{blocking['path']}:{blocking['line']}\n" in result.stderr, result.detail)
    check("the settled-yet-blocking refusal says to split a comment that names findings of different new grades",
          "split it into one comment per grade" in result.stderr, result.detail)
    quoting_title = [earlier_review(5, round_one_body.replace(
        f": fix-now: {text}", f": fix-now: {text}\n- 0123456789ab (P2): fix-later: Quote "
                                   f"**Codex findings graded:** here"))]
    result = posting(quoting_title)
    check("a graded heading that quotes the graded-findings heading does not cut off the grades before it",
          result.code == 2 and result.posted is None and "have no answer" in result.stderr, result.detail)
    pending = [earlier_review(6090833372, round_one_body) | {"state": "PENDING"}]
    result = posting(pending)
    check("a PENDING review's grades are not read as an earlier review's",
          result.code == 2 and result.posted is None and "1 Codex finding(s)" in result.stderr
          and "have no answer" not in result.stderr, result.detail)
    quoted = [earlier_review(5, round_one_body.replace(
        "Posted by merge-lane-3.", f"Quoting:\n**Codex findings graded:**\n- {finding_id} (P1): fix-later: {text}\n"))]
    result = posting(quoted)
    check("only the last graded-findings heading of an earlier review is read, so a quoted fix-later grade cannot "
          "hide the program's own fix-now grade",
          result.code == 2 and result.posted is None and "have no answer" in result.stderr, result.detail)
    fix_next_body = round_one_body.replace("REQUEST_CHANGES", "APPROVE").replace("fix-now", "fix-later")
    result = posting([earlier_review(5, fix_next_body)])
    check("a finding an earlier review graded fix-later needs no new grade and no answer, and the body lists its "
          "earlier grade",
          result.code == 0 and f"- {finding_id} (P1): fix-later, graded in review 5: {text}"
          in (result.posted or {}).get("body", ""), result.detail)
    regraded = json.dumps({"verdict": "APPROVE", "body": "Round 2.", "comments": [],
                           "merge_lane_codex_review_finding_grades":
                               [{"finding": finding_id, "grade": "does-not-hold", "reason": "Unreachable."}]})
    result = run_program(scratch, regraded, arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs,
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([round_one]))
    check("a file that grades an earlier-graded finding again needs no answer and reads no earlier review",
          result.code == 0 and "does-not-hold, Unreachable." in (result.posted or {}).get("body", "")
          and not any(call["arguments"][-1].endswith("reviews?per_page=100") for call in result.calls),
          result.detail)
    for name, reviews in (
            ("no earlier review", []),
            ("an earlier review on another commit", [earlier_review(1, round_one_body, commit="f" * 40)]),
            ("an earlier review by another account", [earlier_review(1, round_one_body, login="mac-claude")]),
            ("an earlier review grading another finding",
             [earlier_review(1, round_one_body.replace(finding_id, "0" * 12))])):
        result = posting(reviews)
        check(f"the ungraded finding is still refused with {name}",
              result.code == 2 and result.posted is None and "1 Codex finding(s)" in result.stderr
              and finding_id in result.stderr, result.detail)
    result = posting([], FAKE_GH_FAILS="earlier-reviews")
    check("a failed read of the earlier reviews is refused, naming the read, and posts nothing",
          result.code == 2 and result.posted is None and "reviews, to find the Codex findings" in result.stderr
          and "502" in result.stderr, result.detail)


def codex_finding_grade_cases(scratch):
    first, second = "Keep the error \u2014 scripts/thing.py:2-2", "Old format \u2014 scripts/thing.py:3-3"
    report = (f"<!-- provenance -->\nSummary.\n\n- [Codex priority P2 (P0 highest)] Keep the error \u2014 "
              f"/cache/pr7-head/scripts/thing.py:2-2\n  Body naming - [P1] not a heading.\n\n- [P3] {second}\n")
    first_id, second_id = codex_finding_id("P2", first), codex_finding_id("P3", second)
    runs = ((HEAD, 0, report),)

    def graded(verdict="APPROVE", comments=None, **keys):
        return json.dumps({"verdict": verdict, "body": "The review body.", "comments": comments or [], **keys})

    all_grades = [{"finding": first_id, "grade": "fix-later"},
                  {"finding": second_id, "grade": "does-not-hold", "reason": "The line is unreachable."}]
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("a verdict review with ungraded Codex findings of both report formats is refused before GitHub, "
          "listing each finding's id, priority and text",
          result.code == 2 and reads_only_earlier_reviews(result) and "2 Codex finding(s)" in result.stderr
          and f"- {first_id}: P2 {first}" in result.stderr and f"- {second_id}: P3 {second}" in result.stderr,
          result.detail)
    result = run_program(scratch, graded(merge_lane_codex_review_finding_grades=all_grades[:1]),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("one ungraded finding among graded ones is refused and named",
          result.code == 2 and "1 Codex finding(s)" in result.stderr and second_id in result.stderr
          and f"- {first_id}:" not in result.stderr, result.detail)
    commented = [finding(2, "fix-later", f"Keep the error (Codex finding {first_id}).")]
    for name, comments in (
            ("a comment of the other grade", [finding(2, "fix-now", f"Keep the error (Codex finding {first_id}).")]),
            ("a dropped comment", [dropped(2, f"Keep the error (Codex finding {first_id}).")]),
            ("a fix-later comment about something else", [finding(2, "fix-later", "Another finding.")]),
            ("a fix-later comment naming the id without \"Codex finding\"",
             [finding(2, "fix-later", f"Keep the error ({first_id}).")])):
        result = run_program(scratch, graded(comments=comments, merge_lane_codex_review_finding_grades=all_grades),
                             arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
        check(f"a fix-later Codex grade whose only comment is {name} is refused",
              result.code == 2 and not result.calls and "names the finding as \"Codex finding <id>\"" in result.stderr, result.detail)
    result = run_program(scratch, graded(
        comments=[finding(2, "fix-later", f"Keep the error (Codex finding {first_id}).")],
        merge_lane_codex_review_finding_grades=[{"finding": first_id, "grade": "dropped"}, all_grades[1]]),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("a dropped Codex grade whose only comment naming it is a fix-later comment is refused, since a dropped "
          "grade needs a dropped comment",
          result.code == 2 and not result.calls and f"- {first_id}: dropped: " in result.stderr
          and "or for dropped no comment with \"dropped\": true" in result.stderr, result.detail)
    for grade in load_posting_program().FINDING_CATEGORIES:
        result = run_program(scratch, graded(merge_lane_codex_review_finding_grades=[
            {"finding": first_id, "grade": grade}, all_grades[1]]), arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
        check(f"a {grade} Codex grade with no comment is refused before GitHub, naming that one finding, since a "
              "program after the post reads that grade only from comments",
              result.code == 2 and not result.calls and "names the finding as \"Codex finding <id>\"" in result.stderr
              and "1 Codex finding(s)" in result.stderr and f"- {first_id}: {grade}: {first}" in result.stderr
              and second_id not in result.stderr, result.detail)
    result = run_program(scratch, graded(
        comments=[finding(2, "fix-later", f"Keep the error (Codex finding {first_id}).")],
        merge_lane_codex_review_finding_grades=[{"finding": first_id, "grade": "fix-later"}, all_grades[1]]),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("a fix-later Codex grade with a fix-later comment naming it posts",
          result.code == 0, result.detail)
    result = run_program(scratch, graded(comments=commented, merge_lane_codex_review_finding_grades=all_grades),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("every finding graded, each acted-on grade with its comment, posts the review, with each grade and "
          "reason in the body and no grade key sent",
          result.code == 0 and result.posted["body"] == (
              "APPROVE\n\nThe review body.\n\n**Codex findings graded:**\n"
              f"- {first_id} (P2): fix-later: {first}\n"
              f"- {second_id} (P3): does-not-hold, The line is unreachable.: {second}")
          and set(result.posted) == {"commit_id", "event", "body", "comments"}, result.detail)
    blocked =[{"finding": first_id, "grade": "fix-now"}, all_grades[1]]
    result = run_program(scratch, graded("REQUEST_CHANGES", [finding(2, "fix-now")],
                                         merge_lane_codex_review_finding_grades=blocked),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("a fix-now Codex grade whose only fix-now comment is about something else is refused",
          result.code == 2 and not result.calls and f"- {first_id}: fix-now" in result.stderr, result.detail)
    result = run_program(scratch, graded("REQUEST_CHANGES", [finding(2, "fix-now", f"Keep the error (Codex finding {first_id}).")],
                                         merge_lane_codex_review_finding_grades=blocked),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    found = fix_round_blocking_findings(load_fix_round_program(), [result.posted]) if result.posted else None
    check("a fix-now Codex grade with a fix-now comment posts, and the fix-round program reads "
          "only that comment as blocking, not the grades section",
          result.code == 0 and isinstance(found, list) and len(found) == 1, f"{found}\n{result.detail}")
    result = run_program(scratch, graded(comments=commented, merge_lane_codex_review_finding_grades=[*all_grades,
                                                               {"finding": "feedfacefeed", "grade": "fix-later"}]),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=runs)
    check("a grade for a finding no report holds is refused",
          result.code == 2 and "feedfacefeed" in result.stderr and "no Codex report" in result.stderr, result.detail)
    for name, entries, words in (
            ("an unknown grade", [{"finding": first_id, "grade": "later"}], "the grade 'later'"),
            ("a does-not-hold grade with no reason", [{"finding": first_id, "grade": "does-not-hold"}], "one-line"),
            ("a two-line reason", [{"finding": first_id, "grade": "does-not-hold", "reason": "a\nb"}], "one-line"),
            ("a reason on another grade", [{"finding": first_id, "grade": "fix-later", "reason": "x"}], "one-line"),
            ("a repeated finding", [all_grades[0], all_grades[0]], "more than once"),
            ("an entry that is not an object", ["x"], "no text"),
            ("grades that are not a list", "x", "not a list")):
        result = run_program(scratch, graded(merge_lane_codex_review_finding_grades=entries), arguments=MERGE_LANE_ARGUMENTS,
                             codex_runs=runs)
        check(f"{name} is refused before GitHub",
              result.code == 2 and not result.calls and words in result.stderr, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 1, None),))
    check("a review whose only Codex run failed posts with no grades and no plan read, its body unchanged",
          result.code == 0 and result.posted["body"] == "APPROVE\n\nThe review body.", result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 1, None), (HEAD, 0, report)))
    check("a failed run does not excuse the findings of another run on the same commit",
          result.code == 2 and "2 Codex finding(s)" in result.stderr, result.detail)
    happened = "Write reports success \u2014 scripts/thing.py:2-2"
    for hashtag_line in ("#false_report_of_success_on_failure yes",
                         "#defect_evidence `record`, transcript abc.jsonl line 40"):
        dropped_report = f"<!-- provenance -->\n- [P2] {happened}\n  The write fails.\n  {hashtag_line}\n"
        happened_id = codex_finding_id("P2", happened)
        result = run_program(scratch, graded(
            comments=[dropped(2, f"The write fails (Codex finding {happened_id}).")],
            merge_lane_codex_review_finding_grades=[{"finding": happened_id, "grade": "dropped"}]),
            arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, dropped_report),))
        check(f"a dropped comment naming a Codex finding whose report says {hashtag_line.split()[0]} "
              f"{hashtag_line.split()[1].strip('`,')} is refused before GitHub, naming the finding",
              result.code == 2 and not result.calls and "cannot be dropped" in result.stderr
              and f"- {happened_id}: {hashtag_line.split()[0]}" in result.stderr
              and "add \"harm\": \"negligible\" to its dropped comment" in result.stderr, result.detail)
    for name, hashtag_lines, refused_by in (
            ("whose report says #defect_evidence record", ("#defect_evidence `record`, transcript abc.jsonl line 40",),
             None),
            ("whose report says #false_report_of_success_on_failure yes", ("#false_report_of_success_on_failure yes",),
             "#false_report_of_success_on_failure"),
            ("whose report says both #false_report_of_success_on_failure yes and #defect_evidence record",
             ("#false_report_of_success_on_failure yes", "#defect_evidence record, transcript abc.jsonl line 40"),
             "#false_report_of_success_on_failure")):
        negligible_report = (f"<!-- provenance -->\n- [P2] {happened}\n  The write fails.\n"
                             + "".join(f"  {line}\n" for line in hashtag_lines))
        happened_id = codex_finding_id("P2", happened)
        result = run_program(scratch, graded(
            comments=[{**dropped(2, f"The write fails (Codex finding {happened_id})."), "harm": "negligible"}],
            merge_lane_codex_review_finding_grades=[{"finding": happened_id, "grade": "dropped"}]),
            arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, negligible_report),))
        if refused_by is None:
            check(f"a dropped comment rating the harm negligible, naming a Codex finding {name}, posts with the "
                  "dropped mark",
                  result.code == 0 and result.posted["comments"][0]["body"].startswith(
                      "**dropped** ") and "harm" not in result.posted["comments"][0],
                  result.detail)
        else:
            check(f"a dropped comment rating the harm negligible, naming a Codex finding {name}, is still refused "
                  "before GitHub, naming the false report of success",
                  result.code == 2 and not result.calls and "cannot be dropped" in result.stderr
                  and f"- {happened_id}: {refused_by} yes" in result.stderr, result.detail)
    judged_report = (f"<!-- provenance -->\n- [P2] {happened}\n  The write fails.\n"
                     f"  #false_report_of_success_on_failure no\n  #defect_evidence judged from the code only\n")
    happened_id = codex_finding_id("P2", happened)
    result = run_program(scratch, graded(
        comments=[dropped(2, f"The write fails (Codex finding {happened_id}).")],
        merge_lane_codex_review_finding_grades=[{"finding": happened_id, "grade": "dropped"}]),
        arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, judged_report),))
    check("a dropped comment naming a Codex finding judged from the code only, with no false report of success, "
          "posts with the dropped mark",
          result.code == 0 and result.posted["comments"][0]["body"].startswith("**dropped** "),
          result.detail)
    on_main_dropped = graded(
        comments=[dropped(2, f"The write fails (Codex finding {happened_id}).")],
        merge_lane_codex_review_finding_grades=[{"finding": happened_id, "grade": "dropped"}])
    on_main_report = judged_report + "  #defect_already_on_main yes\n"
    new_then_added = {"match": (0, json.dumps({happened_id: {"answer": "NEW", "record_id": None, "state": None}}), ""),
                      "add": (0, json.dumps({happened_id: {"record_id": 21, "possible_miss_of": [], "state": "new"}}), "")}
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (0, "", "")})
    check("a dropped comment naming a Codex finding on main that the findings record adds as a new row has the row "
          "decided as dropped, so a later review matching it does not read it as open",
          result.code == 0 and result.posted is not None
          and [call[0] for call in result.match_calls if call[0][0] == "decide"] == [
              ["decide", "21", "--state", "decided-not-worth-fixing", "--decision",
               f"dropped by merge-lane-2's review of pull request 7 at {HEAD}"]], result.detail)
    decide_calls = lambda result: [call[0] for call in result.match_calls if call[0][0] == "decide"]
    not_decided = "these rows as dropped by"
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (1, "", "FAILED: no answer")})
    check("a decide that fails after the review stands, as when the service stored the decision but its reply was "
          "lost, exits 2 naming the row as unconfirmed, not open, with the command that decides it, and says not to "
          "post the review again",
          result.code == 2 and result.posted is not None
          and f"Review 42 stands on pull request 7, but the findings record is not confirmed to hold these rows as dropped by it:\n- row 21 (Codex finding {happened_id}): decide exited 1 "
              f"and printed: FAILED: no answer" in result.stderr
          and " decide 21 --state decided-not-worth-fixing --decision " in result.stderr
          and "reads as an open finding" not in result.stderr
          and "Do not post the review again: review 42 is on pull request 7" in result.stderr, result.detail)
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS, merge_token=None,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (0, "", "")})
    check("a review not posted, as when the merge account's token cannot be read, decides no dropped finding's row, "
          "so nothing needs reopening",
          result.code == 2 and result.posted is None
          and [call[0][0] for call in result.match_calls] == ["match", "add"]
          and "review not posted:" in result.stderr and not_decided not in result.stderr, result.detail)
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS, interrupt=signal.SIGTERM,
                         codex_runs=((HEAD, 0, on_main_report),), FAKE_GH_HANGS="author",
                         findings_record_match={**new_then_added, "decide": (0, "", "")})
    check("SIGTERM while the pull request's author is read, before the post, leaves a dropped finding's row "
          "undecided and posts nothing",
          result.code == 143 and result.posted is None and decide_calls(result) == [], result.detail)
    for name, replies, stated in (
            ("GitHub's copy reads back pending, not submitted", {"FAKE_GH_READ_BACK_STATE": "PENDING"},
             "review 42 was posted on pull request 7, but GitHub's copy differs"),
            ("reading it back fails", {"FAKE_GH_FAILS": "read-back"}, "review 42 was posted, but reading it back"),
            ("its post fails", {"FAKE_GH_FAILS": "post"}, "review may or may not be posted")):
        result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                             codex_runs=((HEAD, 0, on_main_report),),
                             findings_record_match={**new_then_added, "decide": (0, "", "")}, **replies)
        check(f"a review not confirmed to stand, when {name}, decides no dropped finding's row, exits 2, and gives "
              f"the command that decides it should the review stand",
              result.code == 2 and stated in result.stderr and decide_calls(result) == []
              and f"The findings record does not hold these rows as dropped by this review, because a row is decided "
                  f"only once the review is confirmed to stand, and this one was not:\n- row 21 (Codex finding "
                  f"{happened_id})\n" in result.stderr
              and " decide 21 --state decided-not-worth-fixing --decision " in result.stderr
              and "If the review is not on pull request 7, or is there but pending, run none of these commands" in result.stderr,
              result.detail)
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (0, "", "")},
                         FAKE_GH_AUTHOR="ned-review-merge", FAKE_GH_EARLIER_REVIEWS="[[]]",
                         review_plan=CODEX_ONLY_PLAN, FAKE_GH_FAILS="second-post")
    check("when only mac-claude's review with the same verdict fails, merge-lane-2's review stands, so the dropped "
          "finding's row is decided and nothing asks for it to be reopened",
          result.code == 2 and "review 42 by ned-review-merge stands on pull request 7" in result.stderr
          and [call[1] for call in decide_calls(result)] == ["21"] and not_decided not in result.stderr,
          result.detail)
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS, interrupt=signal.SIGTERM,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (0, "", "")},
                         FAKE_FINDINGS_RECORD_HANGS="decide")
    check("SIGTERM during a decide after the review stands exits 2 naming the row as unconfirmed, with its command, "
          "and says not to post the review again",
          result.code == 2 and result.posted is not None
          and f"- row 21 (Codex finding {happened_id}): this command was interrupted" in result.stderr
          and " decide 21 --state decided-not-worth-fixing --decision " in result.stderr
          and "Do not post the review again: review 42 is on pull request 7" in result.stderr, result.detail)
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS, interrupt=signal.SIGTERM,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (0, "", "")},
                         FAKE_GH_AUTHOR="ned-review-merge", FAKE_GH_EARLIER_REVIEWS="[[]]",
                         review_plan=CODEX_ONLY_PLAN, FAKE_FINDINGS_RECORD_HANGS="decide")
    check("SIGTERM during a decide before mac-claude's review with the same verdict is posted says to run the same "
          "command again, which posts only mac-claude's review",
          result.code == 2 and len(result.posts) == 1
          and "this command was interrupted" in result.stderr
          and "run this posting program again with the same arguments and the review file unchanged" in result.stderr
          and "Do not post the review again" not in result.stderr, result.detail)
    still_asked = graded(
        comments=[dropped(2, f"The write fails (Codex finding {happened_id})."),
                  finding(2, "fix-later", f"The write also loses the file (Codex finding {happened_id}).")],
        merge_lane_codex_review_finding_grades=[{"finding": happened_id, "grade": "dropped"}])
    result = run_program(scratch, still_asked, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={**new_then_added, "decide": (0, "", "")})
    check("a Codex finding that a dropped comment and a comment still asking for its fix both name keeps its row "
          "undecided, so a later review does not read it as dropped",
          result.code == 0 and result.posted is not None and decide_calls(result) == [], result.detail)
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={
                             "match": (0, json.dumps({happened_id: {"answer": "NEW", "record_id": 21,
                                                                    "state": "fixed"}}), ""),
                             "add": (0, json.dumps({happened_id: {"record_id": 21, "possible_miss_of": [],
                                                                  "state": "fixed"}}), ""),
                             "decide": (0, "", "")})
    check("a dropped finding whose own row was already decided, here fixed, keeps that decision, so a later match "
          "still reads a possible regression",
          result.code == 0 and result.posted is not None and decide_calls(result) == [], result.detail)
    same_row = {"record_id": 17, "state": "new", "grade": "fix-later", "decision": None}
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={
                             "match": (0, json.dumps({happened_id: {"answer": "SAME", "record": same_row,
                                                                    "possible_regression": False}}), ""),
                             "decide": (0, "", "")})
    check("a dropped finding the match finds SAME as an open row an earlier round recorded has that row decided "
          "once the review stands, so the posted drop and the row agree",
          result.code == 0 and result.posted is not None and [call[1] for call in decide_calls(result)] == ["17"],
          result.detail)
    standing = {"id": 42, "commit_id": HEAD, "user": {"login": "ned-review-merge"}, "state": "COMMENTED",
                "body": f"APPROVE\n\nThe review body.\n\n<!-- review file SHA-256: "
                        f"{hashlib.sha256(on_main_dropped.encode()).hexdigest()} -->"}
    result = run_program(scratch, on_main_dropped, arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, on_main_report),),
                         findings_record_match={
                             "match": (0, json.dumps({happened_id: {"answer": "NEW", "record_id": 21,
                                                                    "state": "new"}}), ""),
                             "add": (0, json.dumps({happened_id: {"record_id": 21, "possible_miss_of": [],
                                                                  "state": "new"}}), ""),
                             "decide": (0, "", "")},
                         FAKE_GH_AUTHOR="ned-review-merge", FAKE_GH_EARLIER_REVIEWS=json.dumps([[standing]]),
                         review_plan=CODEX_ONLY_PLAN)
    check("a rerun that finds merge-lane-2's review already standing, only to post mac-claude's, decides no row, so "
          "a row reopened since the first run keeps its state",
          result.code == 0 and "stands and is not posted again" in result.stdout and decide_calls(result) == []
          and len(result.posts) == 1, result.detail)
    earlier_graded = (f"REQUEST_CHANGES\n\n**Codex findings graded:**\n"
                      f"- {happened_id} (P2): dropped: {happened}")
    result = run_program(scratch, graded(comments=[dropped(2, f"The write fails (Codex finding {happened_id}).")]),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, on_main_report),),
                         FAKE_GH_EARLIER_REVIEWS=json.dumps([[earlier_review(9, earlier_graded)]]),
                         findings_record_match={
                             "match": (0, json.dumps({happened_id: {"answer": "NEW", "record_id": 21, "state": "new"}}), ""),
                             "decide": (0, "", "")})
    check("a rerun after a failed decide, whose match names the row an earlier attempt added for a dropped finding "
          "only an earlier review graded, decides that row before the review posts, adding nothing",
          result.code == 0 and result.posted is not None
          and [call[0][0] for call in result.match_calls] == ["match", "decide"]
          and [call[0][1] for call in result.match_calls if call[0][0] == "decide"] == ["21"], result.detail)
    merge_base, earlier_head = "a" * 40, "b" * 40

    def plan(tier="claude-and-codex-review-and-head-tests-tier", head=HEAD, delta_only=None, delta_tier=None,
             **fields):
        return (0, json.dumps({"head": head, "tier": tier, "delta_only_review_applies": delta_only,
                               "delta_tier": delta_tier, "merge_base": merge_base,
                               "earlier_reviewed_head": earlier_head if delta_only is not None else None,
                               **fields}), "")

    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(("f" * 40, 0, report),),
                         review_plan=plan())
    check("a run record of another commit does not count: at a tier that runs Codex the review is refused",
          result.code == 2 and not result.calls and "no Codex run record" in result.stderr
          and "from the merge base, the base the review plan gives" in result.stderr
          and f"merge-lane-code-review-codex-cell-run-on-pull-request-head.py 7 {merge_base} "
              f"--expected-head-commit {HEAD} --merge-lane-worktrees-and-outputs-directory " in result.stderr,
          result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan=plan("codex-review-and-head-tests-tier"))
    check("no run record at the Codex-only tier is refused",
          result.code == 2 and "codex-review-and-head-tests-tier, which runs Codex" in result.stderr, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan=plan("no-reviewer-tier"))
    check("no run record at no-reviewer-tier posts the review, its body unchanged",
          result.code == 0 and result.posted["body"] == "APPROVE\n\nThe review body.", result.detail)
    check("the review plan reads GitHub with the merge account's token, not the session's gh login",
          result.plan_gh_token == MERGE_TOKEN, (result.plan_gh_token, result.detail))
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(), merge_token=None,
                         review_plan=plan("no-reviewer-tier"))
    check("an unreadable merge account token stops the post before the plan runs, and says why",
          result.code == 2 and not result.calls and result.plan_gh_token is None
          and "the review tier of commit" in result.stderr and "merge account's token" in result.stderr,
          result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan=(3, plan("no-reviewer-tier")[1], "a message has no fast-read command"))
    check("a plan that exits 3 has still printed its tier", result.code == 0, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan=plan(delta_only=True, delta_tier="no-reviewer-tier"))
    check("a delta-only fix round is judged by the delta tier", result.code == 0, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan=plan("no-reviewer-tier", delta_only=False,
                                          delta_tier="claude-and-codex-review-and-head-tests-tier"))
    check("a fix round reviewed whole is judged by the pull request's tier, not the delta tier",
          result.code == 0, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan=plan("no-reviewer-tier", delta_only=True,
                                          delta_tier="codex-review-and-head-tests-tier"))
    check("a delta-only round at a tier that runs Codex is refused though the whole tier is no-reviewer-tier, "
          "and the command it prints runs Codex from the head reviewed before",
          result.code == 2 and "which runs Codex" in result.stderr and "the head reviewed before" in result.stderr
          and f"run-on-pull-request-head.py 7 {earlier_head} " in result.stderr and merge_base not in result.stderr,
          result.detail)
    posting = load_posting_program()
    refusal = None
    try:
        posting.body_with_codex_answers("B", [], {}, None, ("codex-review-and-head-tests-tier", merge_base,
                                        "the merge base"), 7, HEAD, Path("review.json"),
                                        posting.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY)
    except posting.CodexRunRecordUnusable as error:
        refusal = str(error)
    check("with the default outputs directory the printed command names no directory option",
          refusal is not None and f"run-on-pull-request-head.py 7 {merge_base} --expected-head-commit {HEAD}\n" in refusal
          and "--merge-lane-worktrees-and-outputs-directory" not in refusal, refusal)
    for name, reply, words in (
            ("exits with a refusal", (1, "", "pull-request-review-plan: run `git fetch`"), "it exited 1: pull-request-review-plan: run `git fetch`"),
            ("prints no JSON", (0, "not json", ""), "its output is not a plan"),
            ("prints JSON with no tier", (0, json.dumps({"head": HEAD, "delta_only_review_applies": None}), ""),
             "its output is not a plan"),
            ("prints JSON that is not an object", (0, "[]", ""), "its output is not a plan"),
            ("gives another head", plan(head="e" * 40), f"the pull request's head is now {'e' * 40}"),
            ("gives an unknown tier", plan("some-tier"), "the unknown tier 'some-tier'"),
            ("gives no merge base", (0, json.dumps({"head": HEAD, "tier": "no-reviewer-tier",
                                                    "delta_only_review_applies": None, "delta_tier": None}), ""),
             "its output is not a plan")):
        result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(), review_plan=reply)
        check(f"a review plan that {name} stops the post before GitHub and says why",
              result.code == 2 and not result.calls and "the review tier of commit" in result.stderr
              and words in result.stderr, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=(),
                         review_plan_program_missing=True)
    check("a review plan program that cannot be run stops the post before GitHub, saying the plan program is missing",
          result.code == 2 and not result.calls and "the review tier of commit" in result.stderr
          and "can't open file" in result.stderr and "merge account's token" not in result.stderr, result.detail)
    result = run_program(scratch, graded(merge_lane_codex_review_finding_grades=all_grades),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=(), review_plan=plan("no-reviewer-tier"))
    check("grades with no run record at no-reviewer-tier are refused, saying to remove them",
          result.code == 2 and "grades Codex findings, but no Codex run" in result.stderr
          and "which runs no Codex" in result.stderr, result.detail)
    result = run_program(scratch, graded(merge_lane_codex_review_finding_grades=all_grades),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=(), review_plan=plan())
    check("grades with no run record at a tier that runs Codex are refused with the command that runs it",
          result.code == 2 and not result.calls and "no Codex run record" in result.stderr
          and f"run-on-pull-request-head.py 7 {merge_base} --expected-head-commit {HEAD}" in result.stderr
          and "Remove" not in result.stderr, result.detail)
    result = run_program(scratch, graded(codex_review_not_run_reason="no-reviewer-tier"),
                         arguments=MERGE_LANE_ARGUMENTS, codex_runs=(), review_plan=plan("no-reviewer-tier"))
    check("the removed not-run declaration is refused like any other extra key",
          result.code == 2 and "exactly" in result.stderr, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, None),))
    check("a run recorded as a success whose report cannot be read is refused",
          result.code == 2 and not result.calls and "its report could not be read" in result.stderr, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, "0", report),))
    check("a run record with a field of the wrong type is refused",
          result.code == 2 and "wrong type" in result.stderr, result.detail)
    review_object = {"findings": [{"title": "[P2] Keep the error", "body": "B", "priority": 2,
                                   "code_location": {"absolute_file_path": "/cache/pr7-head/scripts/thing.py",
                                                     "line_range": {"start": 2, "end": 2}}}],
                     "overall_correctness": "patch is incorrect", "overall_explanation": "E"}
    for form, report_text in (("bare", json.dumps(review_object, indent=2)),
                              ("inside a ```json fence", "```json\n" + json.dumps(review_object) + "\n```\n")):
        result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS,
                             codex_runs=((HEAD, 0, "<!-- provenance: runtime=codex-exec-review -->\n" + report_text),))
        check(f"a successful run whose report is Codex's review object, {form}, is read through the cell's "
              "conversion, so its finding needs a grade under the id it has in prose",
              result.code == 2 and reads_only_earlier_reviews(result) and "1 Codex finding(s)" in result.stderr
              and f"- {first_id}: P2 {first}" in result.stderr, result.detail)
    unconvertible = "<!-- provenance: runtime=codex-exec-review -->\n" + json.dumps({"findings": ["x"],
                                                                                    "overall_explanation": "E"})
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, unconvertible),))
    check("a successful run whose report is a review object the conversion refuses is refused before GitHub, "
          "naming the report, printing its text and the rerun command that names the head commit",
          result.code == 2 and not result.calls and "codex-code-review-report.md" in result.stderr
          and "cannot turn into finding lines" in result.stderr and '"findings": ["x"]' in result.stderr
          and "merge-lane-code-review-codex-cell-run-on-pull-request-head.py 7 base0 "
              f"--expected-head-commit {HEAD} --merge-lane-worktrees-and-outputs-directory " in result.stderr
          and "\n  GIT_AUTHOR_NAME=merge-lane-2 " in result.stderr,
          result.detail)
    for wrapper, report_text in (("text before its ```json fence",
                                  "Here is the review:\n```json\n" + json.dumps(review_object) + "\n```\n"),
                                 ("a fence written ``` json", "``` json\n" + json.dumps(review_object) + "\n```\n")):
        result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS,
                             codex_runs=((HEAD, 0, "<!-- provenance: runtime=codex-exec-review -->\n" + report_text),))
        check(f"a successful run whose report is Codex's review object with {wrapper}, which neither "
              "converter takes, is refused before GitHub, not posted as a review with no Codex finding",
              result.code == 2 and not result.calls and "holds a JSON \"findings\" list" in result.stderr
              and "Keep the error" in result.stderr, result.detail)
    escaped_key = "Here is the review:\n" + json.dumps(review_object).replace('"findings"', '"\\u0066indings"')
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS,
                         codex_runs=((HEAD, 0, "<!-- provenance: runtime=codex-exec-review -->\n" + escaped_key),))
    check("a successful run whose wrapped review object writes its \"findings\" key with a JSON escape is "
          "refused before GitHub, not posted as a review with no Codex finding",
          result.code == 2 and not result.calls and "holds a JSON \"findings\" list" in result.stderr,
          result.detail)
    review_json = json.dumps(review_object)
    for malformed, report_text in (
            ("a trailing comma", "Here is the review:\n" + review_json[:-1] + ",}"),
            ("a raw newline inside a string", "Here is the review:\n" + review_json.replace("Keep the error",
                                                                                             "Keep\nthe error")),
            ("its end cut off", "Here is the review:\n" + review_json[:len(review_json) // 2]),
            ("its opening brace missing", "Here is the review:\n" + review_json[1:]),
            ("its opening brace missing, in a ```json fence", "```json\n" + review_json[1:-1] + ",}\n```\n")):
        result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS,
                             codex_runs=((HEAD, 0, "<!-- provenance: runtime=codex-exec-review -->\n" + report_text),))
        check(f"a successful run whose wrapped review object is not valid JSON, with {malformed}, is refused "
              "before GitHub, not posted as a review with no Codex finding",
              result.code == 2 and not result.calls and "holds a JSON \"findings\" list" in result.stderr,
              result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((
        HEAD, 0, "<!-- provenance: runtime=codex-exec-review -->\n"
                 'No issues found. An empty review is `{"findings": [], "overall_explanation": "E"}`.'),))
    check("a successful run whose clean prose report quotes a whole review object whose findings list is "
          "empty is posted, not refused",
          result.code == 0 and "holds a JSON \"findings\" list" not in result.stderr, result.detail)
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((
        HEAD, 0, "<!-- provenance: runtime=codex-exec-review -->\n"
                 'No issues found. The converter now reads text such as `"findings": [{` before it posts.'),))
    check("a successful run whose clean prose report quotes '\"findings\": [{' is refused, as the program's "
          "docstring names under Not handled, so no malformed review object is posted as clean",
          result.code == 2 and not result.calls and "holds a JSON \"findings\" list" in result.stderr,
          result.detail)
    surrogate_title = "<!-- provenance: runtime=codex-exec-review -->\n" + json.dumps(review_object).replace(
        "Keep the error", "Keep \\ud800 the error")
    result = run_program(scratch, graded(), arguments=MERGE_LANE_ARGUMENTS, codex_runs=((HEAD, 0, surrogate_title),))
    check("a successful run whose review object's title holds a lone surrogate escape is refused, not a traceback",
          result.code == 2 and not result.calls and "not valid UTF-8" in result.stderr
          and "Traceback" not in result.stderr, result.detail)
    case = Path(tempfile.mkdtemp(dir=scratch))
    (case / "cx" / "pr7-base").mkdir(parents=True)
    (case / "cx" / "pr7-base" / "codex-review-run-record.json").write_text("{not json")
    review_file = case / "review.json"
    review_file.write_text(graded())
    completed = subprocess.run(
        [sys.executable, str(PROGRAM), *MERGE_LANE_ARGUMENTS, "--merge-lane-worktrees-and-outputs-directory",
         str(case), str(review_file)], capture_output=True, text=True)
    check("a run record that is not JSON is refused, naming the file",
          completed.returncode == 2 and "could not be read" in completed.stderr
          and "codex-review-run-record.json" in completed.stderr, completed.stderr)
    result = run_program(scratch, json.dumps({"verdict": "APPROVE", "body": "B", "comments": [],
                                              "merge_lane_codex_review_finding_grades": []}))
    check("mac-claude's file may not carry the merge-lane Codex keys",
          result.code == 2 and "exactly" in result.stderr, result.detail)


def review_plan_reply(tier, delta_tier=None):
    return 0, json.dumps({"head": HEAD, "tier": tier, "delta_only_review_applies": delta_tier is not None,
                          "delta_tier": delta_tier, "merge_base": "b" * 40, "earlier_reviewed_head": "c" * 40}), ""


NO_REVIEWER_PLAN = review_plan_reply("no-reviewer-tier")
CODEX_ONLY_PLAN = review_plan_reply("codex-review-and-head-tests-tier")
CLAUDE_AND_CODEX_PLAN = review_plan_reply("claude-and-codex-review-and-head-tests-tier")


def review_as_github_holds_it(review_id, posted, login, state):
    return {"id": review_id, "body": posted["body"], "commit_id": posted["commit_id"], "state": state,
            "user": {"login": login}}


def mac_claude_verdict_review_cases(scratch):
    """The verdict the program also posts as mac-claude, on a pull request ned-review-merge opened whose review
    tier runs no Claude reviewer."""
    def post(review_text, earlier=(), author="ned-review-merge", review_plan=CODEX_ONLY_PLAN, **replies):
        return run_program(scratch, review_text, arguments=MERGE_LANE_ARGUMENTS, review_plan=review_plan,
                           FAKE_GH_AUTHOR=author, FAKE_GH_EARLIER_REVIEWS=json.dumps([list(earlier)]), **replies)

    def line(review_id=42, tier="codex-review-and-head-tests-tier", lane="merge-lane-2"):
        return (f"{lane} gave this verdict in ned-review-merge's review {review_id}; no Claude reviewer ran, "
                f"because the review tier, {tier}, calls for none.")

    def second(verdict, **fields):
        return TOKEN, {"commit_id": HEAD, "event": verdict, "body": f"{verdict}\n\n{line(**fields)}", "comments": []}

    def sha256_line(review_text):
        return f"<!-- review file SHA-256: {hashlib.sha256(review_text.encode()).hexdigest()} -->"

    approve = review("APPROVE", comments=[finding(2, "fix-later")])
    approved = post(approve)
    check("an approval on a pull request ned-review-merge opened, at a tier with no Claude reviewer, is posted as "
          "ned-review-merge and then as mac-claude, whose review names the merge-lane and says no Claude reviewer ran",
          approved.code == 0 and approved.posts == [
              (MERGE_TOKEN, {"commit_id": HEAD, "event": "COMMENT",
                             "body": f"APPROVE\n\nThe review body.\n\n{sha256_line(approve)}",
                             "comments": [{"path": "scripts/thing.py", "line": 2,
                                           "body": "**fix-later** Finding on line 2."}]}),
              second("APPROVE")]
          and "review 42 posted on pull request 7 by ned-review-merge as COMMENT, verdict APPROVE" in approved.stdout
          and "review 43 posted on pull request 7 by mac-claude as APPROVE, verdict APPROVE" in approved.stdout
          and "reads back as APPROVED" in approved.stdout
          and TOKEN not in approved.stdout + approved.stderr, approved.detail)

    request = review("REQUEST_CHANGES", comments=[
        finding(2, "fix-now"),
        {"path": "scripts/other.py", "line": 9, "body": "Outside.", "finding_category": "fix-now"}])
    requested = post(request, GIT_AUTHOR_NAME="merge-lane-3")
    check("a request for changes there is posted as ned-review-merge and then as mac-claude, naming the merge-lane "
          "that runs the program",
          requested.code == 0 and len(requested.posts) == 2
          and requested.posts[0][1]["event"] == "COMMENT" and requested.posts[1] == second(
              "REQUEST_CHANGES", lane="merge-lane-3")
          and "review 43 posted on pull request 7 by mac-claude as REQUEST_CHANGES" in requested.stdout,
          requested.detail)
    if len(requested.posts) == 2:
        found = fix_round_blocking_findings(load_fix_round_program(), [posted for _, posted in requested.posts],
                                            ["ned-review-merge", "mac-claude"])
        check("the fix-round program reads each blocking finding of the two reviews once, one moved into the body "
              "before the review file's SHA-256 included",
              isinstance(found, list) and [(comment["path"], comment["body"]) for comment in found] == [
                  ("scripts/thing.py", "**Blocks** Finding on line 2."), ("scripts/other.py", "**Blocks** Outside.")],
              found)
    overruled = post(review("APPROVE", comments=[finding(2, "fix-now")]))
    check("an APPROVE file with a fix-now comment is posted as a request for changes by both accounts",
          overruled.code == 0 and [posted["body"].split("\n")[0] for _, posted in overruled.posts]
          == ["REQUEST_CHANGES"] * 2 and overruled.posts[1][1]["event"] == "REQUEST_CHANGES", overruled.detail)

    for name, plan, tier, runs in (
            ("no-reviewer-tier with no Codex run", NO_REVIEWER_PLAN, "no-reviewer-tier", ()),
            ("a delta tier that runs no Claude reviewer", review_plan_reply(
                "claude-and-codex-review-and-head-tests-tier", "no-reviewer-tier"), "no-reviewer-tier", None)):
        result = post(approve, review_plan=plan, codex_runs=runs)
        check(f"{name} posts the verdict as mac-claude too",
              result.code == 0 and result.posts[1:] == [second("APPROVE", tier=tier)], result.detail)

    for name, replies in (
            ("the tier runs a Claude reviewer", {"review_plan": CLAUDE_AND_CODEX_PLAN}),
            ("the delta tier runs a Claude reviewer", {"review_plan": review_plan_reply(
                "codex-review-and-head-tests-tier", "claude-and-codex-review-and-head-tests-tier")}),
            ("an account sorting before ned-review-merge opened the pull request",
             {"author": "an author", "review_plan": None}),
            ("an account sorting after ned-review-merge opened the pull request",
             {"author": "ubuntu-claude", "review_plan": None})):
        result = post(approve, **replies)
        check(f"when {name}, only ned-review-merge's review is posted, without the review file's SHA-256",
              result.code == 0 and [posted["body"] for _, posted in result.posts] == ["APPROVE\n\nThe review body."],
              result.detail)
    result = post(json.dumps({"body": "Read it."}), FAKE_GH_GATE_ISSUE=json.dumps(
        [{"created_at": "2026-11-20T11:00:00Z", "updated_at": "2026-11-20T11:00:00Z"}]))
    check("a review with no verdict is not posted as mac-claude",
          result.code == 0 and [posted["body"] for _, posted in result.posts] == ["Read it."], result.detail)

    result = post(approve, review_text_written_by_review_plan=request)
    check("a review file edited while the checks run is posted, by its SHA-256 too, as it was first read",
          result.code == 0 and [posted["body"].split("\n")[0] for _, posted in result.posts] == ["APPROVE"] * 2
          and result.posts[0][1]["body"].endswith(sha256_line(approve)), result.detail)

    result = post(approve, codex_runs=((HEAD, 0, "- [P1] A finding — scripts/thing.py:2\n"),))
    check("when a Codex finding has no grade, nothing is posted as either account",
          result.code == 2 and not result.posts and "have no grade" in result.stderr, result.detail)
    result = post(approve, codex_runs=())
    check("when the tier runs Codex and no Codex run names the commit, nothing is posted as either account",
          result.code == 2 and not result.posts and "no Codex run record" in result.stderr, result.detail)
    for name, replies, words in (
            ("the review plan fails", {"review_plan": (1, "", "plan broke")},
             "the review tier of commit " + HEAD + " could not be read"),
            ("mac-claude's token is missing", {"token": None}, "could not read mac-claude's token"),
            ("the reviews already posted cannot be read", {"FAKE_GH_FAILS": "earlier-reviews"},
             "reading the reviews already posted failed: gh exited 1"),
            ("GIT_AUTHOR_NAME is no merge-lane's name", {"GIT_AUTHOR_NAME": "cold-read-research"},
             "GIT_AUTHOR_NAME is 'cold-read-research', not a merge-lane's name")):
        result = post(approve, **replies)
        check(f"when {name}, the program exits 2 with nothing posted as either account",
              result.code == 2 and not result.posts and "review not posted: " in result.stderr
              and words in result.stderr, result.detail)

    stands = "review 42 by ned-review-merge stands on pull request 7"
    result = post(approve, FAKE_GH_FAILS="second-post")
    check("when posting as mac-claude fails, the program says ned-review-merge's review stands and that a rerun "
          "posts only what is missing, and exits 2",
          result.code == 2 and len(result.posts) == 2 and stands in result.stderr
          and "posting the review as mac-claude failed: gh exited 1" in result.stderr
          and "posts only what is missing" in result.stderr and "by mac-claude as" not in result.stdout, result.detail)
    result = post(approve, FAKE_GH_FAILS="second-read-back")
    check("when reading mac-claude's review back fails, the program says both reviews were posted and exits 2",
          result.code == 2 and stands in result.stderr
          and "review 43 was posted, but reading it back failed" in result.stderr
          and "that run posts only it" not in result.stderr, result.detail)
    result = post(approve, FAKE_GH_HANGS="second-post", interrupt=signal.SIGTERM)
    check("a SIGTERM while posting as mac-claude kills gh, says ned-review-merge's review stands and exits 2",
          result.code == 2 and stands in result.stderr and not result.gh_left_running
          and "posting the review as mac-claude failed: this command was interrupted" in result.stderr, result.detail)
    result = post(approve, FAKE_GH_FAILS="post")
    check("when posting as ned-review-merge fails, nothing is posted as mac-claude and the message says a rerun "
          "posts only what is missing",
          result.code == 2 and len(result.posts) == 1
          and "posting the review as ned-review-merge failed" in result.stderr
          and "posts only what is missing" in result.stderr and "stands" not in result.stderr, result.detail)
    result = post(approve, FAKE_GH_FAILS="read-back")
    check("when reading ned-review-merge's review back fails, the message says a rerun posts mac-claude's",
          result.code == 2 and len(result.posts) == 1 and "review 42 was posted, but reading it back failed"
          in result.stderr and "that run posts only it" in result.stderr, result.detail)
    result = post(approve, FAKE_GH_READ_BACK_STATE="PENDING")
    check("when GitHub's copy of ned-review-merge's review differs, nothing is posted as mac-claude",
          result.code == 2 and len(result.posts) == 1 and "differs from what was asked for" in result.stderr,
          result.detail)

    if len(approved.posts) != 2 or len(requested.posts) != 2:
        return
    first = review_as_github_holds_it(42, approved.posts[0][1], "ned-review-merge", "COMMENTED")
    mac_claude = review_as_github_holds_it(43, approved.posts[1][1], "mac-claude", "APPROVED")
    no_verdict = {**first, "id": 44, "body": "Read it."}
    for name, earlier in (
            ("no mac-claude review", [first]),
            ("a later review with no verdict, and a Claude reviewer's", [first, no_verdict, {
                **mac_claude, "body": "APPROVE\n\nLooks right."}]),
            ("a mac-claude review with no body", [first, {**mac_claude, "body": None}]),
            ("a mac-claude review that names it and gives the other verdict",
             [first, {**mac_claude, "state": "CHANGES_REQUESTED"}]),
            ("a dismissed mac-claude review", [first, {**mac_claude, "state": "DISMISSED"}]),
            ("a mac-claude review of a ned-review-merge review whose id begins with the same digits",
             [first, {**mac_claude, "body": f"APPROVE\n\n{line(review_id=421)}"}]),
            ("the same line by another account", [first, {**mac_claude, "user": {"login": "ubuntu-claude"}}]),
            ("a mac-claude review on another commit", [first, {**mac_claude, "commit_id": "e" * 40}])):
        result = post(approve, earlier)
        check(f"a rerun that finds its ned-review-merge review and {name} posts only as mac-claude",
              result.code == 0 and result.posts == [second("APPROVE")]
              and "review 42, which an earlier run posted on pull request 7 by ned-review-merge" in result.stdout,
              result.detail)
    request_first = review_as_github_holds_it(42, requested.posts[0][1], "ned-review-merge", "COMMENTED")
    result = post(request, [request_first])
    check("a rerun of a request for changes posts only its mac-claude review",
          result.code == 0 and result.posts == [second("REQUEST_CHANGES")], result.detail)
    result = post(approve, [first], FAKE_GH_FAILS="post")
    check("a rerun whose post as mac-claude fails says ned-review-merge's review stands and exits 2",
          result.code == 2 and len(result.posts) == 1 and stands in result.stderr, result.detail)
    for name, earlier in (
            ("both reviews", [first, mac_claude]),
            ("both reviews of a request for changes", [request_first, {
                **review_as_github_holds_it(43, requested.posts[1][1], "mac-claude", "CHANGES_REQUESTED")}])):
        result = post(request if "request" in name else approve, earlier)
        check(f"a rerun that finds {name} posts nothing, names both and exits 0",
              result.code == 0 and not result.posts and "review 42, " in result.stdout
              and "review 43, mac-claude's with the same verdict, stands" in result.stdout, result.detail)
    for name, earlier in (
            ("on another commit", [{**first, "commit_id": "e" * 40}, {**mac_claude, "commit_id": "e" * 40}]),
            ("by another account", [{**first, "user": {"login": "ubuntu-claude"}}]),
            ("by an account GitHub no longer names", [{**first, "user": None}]),
            ("followed by a ned-review-merge verdict from another file", [first, {**request_first, "id": 45}]),
            ("from another file with the same verdict and body text", [
                {**first, "body": first["body"].replace(sha256_line(approve), sha256_line(request))}])):
        result = post(approve, earlier)
        check(f"a review {name} does not stand for this file's, so both accounts post",
              result.code == 0 and [token for token, _ in result.posts] == [MERGE_TOKEN, TOKEN], result.detail)
    result = post(approve, [{key: value for key, value in first.items() if key != "state"}])
    check("a review GitHub returned without a state stops the post before anything is posted",
          result.code == 2 and not result.posts and "reading the reviews already posted failed" in result.stderr,
          result.detail)


def merge_account_comment_review_cases(scratch):
    """The reviews ned-review-merge posts as COMMENT: its verdict on a pull request it opened, and
    the review with no verdict that answers the gate's refusal for new activity."""
    fix_round = load_fix_round_program()
    result = run_program(scratch, review("REQUEST_CHANGES", comments=[finding(2, "fix-now")]),
                         arguments=MERGE_LANE_ARGUMENTS, FAKE_GH_AUTHOR="ned-review-merge",
                         review_plan=CLAUDE_AND_CODEX_PLAN)
    check("merge-lane-2's request for changes on a pull request ned-review-merge opened is posted as "
          "COMMENT, keeping the verdict line, the blocking count and the blocking mark",
          result.code == 0 and result.posted == {
              "commit_id": HEAD, "event": "COMMENT",
              "body": "REQUEST_CHANGES\n\n**Blocking: 1**\n\n**Merge-lane: merge-lane-2**\n\nThe review body.",
              "comments": [{"path": "scripts/thing.py", "line": 2, "body": "**Blocks** Finding on line 2."}]}
          and "by ned-review-merge as COMMENT, verdict REQUEST_CHANGES" in result.stdout
          and "reads back as COMMENTED" in result.stdout, result.detail)
    if result.posted:
        found = fix_round_blocking_findings(fix_round, [result.posted])
        check("the fix-round program reads that COMMENT review's blocking finding",
              isinstance(found, list) and [comment["line"] for comment in found] == [2], found)
        check("the fix-round program counts that COMMENT review, which opens with REQUEST_CHANGES, as "
              "asking for a fix-round",
              fix_round.does_merge_lane_review_ask_for_fix_round({"state": "COMMENTED", "body": result.posted["body"]},
                                                                 "ned-review-merge", "ned-review-merge"), result.posted)

    result = run_program(scratch, review("APPROVE", comments=[finding(2, "fix-later")]),
                         arguments=MERGE_LANE_ARGUMENTS, FAKE_GH_AUTHOR="ned-review-merge",
                         review_plan=CLAUDE_AND_CODEX_PLAN)
    check("merge-lane-2's approval on a pull request ned-review-merge opened is posted as COMMENT "
          "opening with APPROVE, its finding opened with its category mark",
          result.code == 0 and result.posted is not None and result.posted["event"] == "COMMENT"
          and result.posted["body"] == "APPROVE\n\nThe review body."
          and result.posted["comments"][0]["body"] == "**fix-later** Finding on line 2.", result.detail)

    read = "Read the two issue comments since my review; neither raises a finding."
    latest = json.dumps([merge_lane_review_page(5, "APPROVED", "2026-11-20T10:00:00Z")])
    result = run_program(scratch, json.dumps({"body": read}), arguments=MERGE_LANE_ARGUMENTS,
                         FAKE_GH_GATE_REVIEWS=latest,
                         FAKE_GH_GATE_ISSUE=json.dumps([{"created_at": "2026-11-20T11:00:00Z",
                                                         "updated_at": "2026-11-20T11:00:00Z"}]))
    check("a review file with only a body, on a pull request with an issue comment after merge-lane-2's "
          "latest review, is posted as COMMENT with the body as written and no comments",
          result.code == 0 and result.posted == {"commit_id": HEAD, "event": "COMMENT", "body": read,
                                                 "comments": []}
          and "as COMMENT, no verdict" in result.stdout, result.detail)
    check("the gate counted the activity with the merge account's token",
          any(call["arguments"][:2] == ["api", "repos/nedsnodes/nedsnodes/issues/7/comments"]
              and call["token"] == MERGE_TOKEN for call in result.calls), result.detail)

    result = run_program(scratch, json.dumps({"body": read}), arguments=MERGE_LANE_ARGUMENTS,
                         FAKE_GH_GATE_REVIEWS=latest,
                         FAKE_GH_GATE_INLINE=json.dumps([{"created_at": "2026-11-20T09:00:00Z",
                                                          "updated_at": "2026-11-20T09:30:00Z",
                                                          "pull_request_review_id": 3}]))
    check("a review file with only a body, when nothing was posted or edited after merge-lane-2's latest "
          "review, exits 2 without posting and says a verdict review is what is due",
          result.code == 2 and result.posted is None
          and "review not posted: the review file" in result.stderr
          and "holds a review with no verdict" in result.stderr
          and "give the file your verdict and findings" in result.stderr, result.detail)

    result = run_program(scratch, json.dumps({"body": read}), arguments=MERGE_LANE_ARGUMENTS,
                         FAKE_GH_FAILS="gate-reviews")
    check("a review file with only a body exits 2 without posting when the gate cannot count the activity, "
          "naming the gate's error",
          result.code == 2 and result.posted is None
          and "review not posted: counting the pull request's activity failed: " in result.stderr
          and "GATE COULD NOT RUN: could not read the reviews of pull request 7" in result.stderr, result.detail)

    result = run_program(scratch, json.dumps({"body": "  "}), arguments=MERGE_LANE_ARGUMENTS)
    check("a review file with only an empty body exits 2 and calls no gh",
          result.code == 2 and not result.calls and "has no \"body\" text" in result.stderr, result.detail)

    result = run_program(scratch, json.dumps({"body": read}))
    check("a review file with only a body, as mac-claude, is refused as a file without a verdict",
          result.code == 2 and not result.calls
          and "exactly \"verdict\", \"body\" and \"comments\"" in result.stderr
          and "for a review with no verdict" not in result.stderr, result.detail)


def merge_lane_cases(scratch):
    """merge-lane-2's categorized review file, posted as ned-review-merge."""
    must, nxt, maintenance, later = (finding(2, "fix-now"), finding(3, "fix-later"),
                                     finding(4, "fix-now"), finding(1, "fix-later"))
    result = run_program(scratch, review("REQUEST_CHANGES", comments=[must, nxt, maintenance, later]),
                         arguments=MERGE_LANE_ARGUMENTS)
    check("merge-lane-2's file is posted as REQUEST_CHANGES with the merge account's token, the "
          "fix-now count in the body, each fix-now comment opened with the blocking mark, "
          "each other comment opened with its category in bold, and no finding_category key sent",
          result.code == 0 and result.posted == {
              "commit_id": HEAD, "event": "REQUEST_CHANGES",
              "body": "REQUEST_CHANGES\n\n**Blocking: 2**\n\n**Merge-lane: merge-lane-2**\n\nThe review body.",
              "comments": [
                  {"path": "scripts/thing.py", "line": 2, "body": "**Blocks** Finding on line 2."},
                  {"path": "scripts/thing.py", "line": 3, "body": "**fix-later** Finding on line 3."},
                  {"path": "scripts/thing.py", "line": 4, "body": "**Blocks** Finding on line 4."},
                  {"path": "scripts/thing.py", "line": 1,
                   "body": "**fix-later** Finding on line 1."}]}
          and len(result.calls) == 4 and all(call["token"] == MERGE_TOKEN for call in result.calls)
          and "by ned-review-merge as REQUEST_CHANGES" in result.stdout
          and MERGE_TOKEN not in result.stdout + result.stderr, result.detail)
    merge_lane_posted = result.posted

    fix_round = load_fix_round_program()
    result = run_program(scratch, review("REQUEST_CHANGES", comments=[must]), arguments=MERGE_LANE_ARGUMENTS,
                         GIT_AUTHOR_NAME="merge-lane-1")
    check("a merge-lane's request for changes names the merge-lane GIT_AUTHOR_NAME names on the line after the "
          "count, and the fix-round program reads that merge-lane back from the posted body",
          result.code == 0 and result.posted is not None
          and result.posted["body"].startswith("REQUEST_CHANGES\n\n**Blocking: 1**\n\n**Merge-lane: merge-lane-1**\n\n")
          and fix_round.read_merge_lane_that_posted_changes_requested_review_from_body(result.posted) == "merge-lane-1",
          result.detail)
    for name in ("", "cold-read-research", "merge-lane-", "merge-lane-1 "):
        result = run_program(scratch, review("REQUEST_CHANGES", comments=[must]), arguments=MERGE_LANE_ARGUMENTS,
                             GIT_AUTHOR_NAME=name)
        check(f"a request for changes with GIT_AUTHOR_NAME {name!r}, not a merge-lane's name, exits 2 without "
              "posting and says how to post it",
              result.code == 2 and result.posted is None
              and f"GIT_AUTHOR_NAME is {name!r}, not a merge-lane's name" in result.stderr
              and "GIT_AUTHOR_NAME=merge-lane-1 python3 scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py"
              in result.stderr, result.detail)
    result = run_program(scratch, review("APPROVE", comments=[nxt]), arguments=MERGE_LANE_ARGUMENTS,
                         GIT_AUTHOR_NAME="cold-read-research", FAKE_GH_AUTHOR="an author")
    check("an approval needs no merge-lane name, so it posts whatever GIT_AUTHOR_NAME is, with no merge-lane line",
          result.code == 0 and result.posted is not None and result.posted["body"] == "APPROVE\n\nThe review body.",
          result.detail)

    result = run_program(scratch, review("APPROVE", comments=[finding(2, "fix-later"),
                                                              finding(3, "fix-later")]),
                         arguments=MERGE_LANE_ARGUMENTS, FAKE_GH_AUTHOR="an author")
    check("merge-lane-2's file with no fix-now comment is posted as an approval with event "
          "APPROVE on another author's pull request, and states no blocking count",
          result.code == 0 and result.posted is not None and result.posted["event"] == "APPROVE"
          and result.posted["body"] == "APPROVE\n\nThe review body."
          and "Blocks" not in json.dumps(result.posted["comments"]), result.detail)
    result = run_program(scratch, review("APPROVE", comments=[finding(2, "fix-now")]),
                         arguments=MERGE_LANE_ARGUMENTS)
    check("merge-lane-2's APPROVE file with a fix-now comment is posted as REQUEST_CHANGES",
          result.code == 0 and result.posted is not None
          and result.posted["event"] == "REQUEST_CHANGES"
          and result.posted["body"].startswith("REQUEST_CHANGES\n\n**Blocking: 1**\n\n"),
          result.detail)

    for name, comments, verdict, reason in (
            ("a finding without a category", [{"path": "p", "line": 1, "body": "b"}], "APPROVE",
             "and either a \"finding_category\" with an optional \"nit\": true, or \"dropped\": true"),
            ("a finding whose category is not one of the two", [finding(2, "blocking")],
             "APPROVE", "whose \"finding_category\" is 'blocking', not one of fix-now, fix-later"),
            ("a finding whose category is a retired grade name, which the posting program no longer accepts",
             [finding(2, "fix-next")], "APPROVE", "whose \"finding_category\" is 'fix-next', not one of fix-now, fix-later"),
            ("a finding whose category is not text", [finding(2, ["fix-now"])],
             "REQUEST_CHANGES", "whose \"finding_category\" is ['fix-now'], not one of"),
            ("a finding opening with a hand-written blocking mark",
             [finding(2, "fix-now", "**Blocks** b")], "REQUEST_CHANGES",
             "comment on scripts/thing.py:2 whose body already opens with the blocking mark "
             "**Blocks**; this program writes that mark for each fix-now comment, so remove the mark "
             "from the start of its \"body\""),
            ("a fix-later finding opening, after spaces, with a hand-written mark",
             [finding(3, "fix-later", "  **Blocks:** b")], "APPROVE",
             "already opens with the blocking mark **Blocks:**"),
            ("a finding opening with a hand-written category mark",
             [finding(3, "fix-later", "**fix-later** b")], "APPROVE",
             "comment on scripts/thing.py:3 whose body already opens with the category mark "
             "**fix-later**, or its retired grade name's, the bold opening that names the finding's grade; this "
             "program writes that mark from the comment's \"finding_category\", \"nit\" and \"dropped\", so remove "
             "the mark from the start of its \"body\""),
            ("a finding opening with a hand-written mark of a retired grade name",
             [finding(3, "fix-later", "**file-for-later** b")], "APPROVE",
             "comment on scripts/thing.py:3 whose body already opens with the category mark **fix-later**, or its "
             "retired grade name's"),
            ("a REQUEST_CHANGES verdict with nothing fix-now", [finding(2, "fix-later")],
             "REQUEST_CHANGES", "has the verdict 'REQUEST_CHANGES' but no comment whose "
                                "\"finding_category\" is fix-now; this program posts "
                                "REQUEST_CHANGES only for a fix-now comment, so it refuses"),
            ("a REQUEST_CHANGES verdict with only a dropped finding", [dropped(2)],
             "REQUEST_CHANGES", "has the verdict 'REQUEST_CHANGES' but no comment whose "
                                "\"finding_category\" is fix-now"),
            ("a COULD_NOT_REVIEW verdict", [], "COULD_NOT_REVIEW",
             "has the verdict 'COULD_NOT_REVIEW'"),
            ("a nit whose category is fix-now", [nit(2, category="fix-now")], "REQUEST_CHANGES",
             "comment on scripts/thing.py:2 with \"nit\": true whose \"finding_category\" is 'fix-now'; "
             "only a fix-later finding can be a nit, so make its category fix-later or omit the "
             "\"nit\" key"),
            ("a \"nit\" of false", [nit(2, value=False)], "APPROVE",
             "comment on scripts/thing.py:2 whose \"nit\" is False; give \"nit\" only as the JSON value true, "
             "on a nit, a small fix that names no failure, such as a misspelt name, and omit the \"nit\" key "
             "from any other comment"),
            ("a \"nit\" of 1", [nit(2, value=1)], "APPROVE", "whose \"nit\" is 1; give \"nit\" only as the JSON value true"),
            ("a \"nit\" of the text true", [nit(2, value="true")], "APPROVE",
             "whose \"nit\" is 'true'; give \"nit\" only as the JSON value true"),
            ("a nit opening with a hand-written nit mark", [nit(2, "**fix-later, nit** b")], "APPROVE",
             "comment on scripts/thing.py:2 whose body already opens with the category mark "
             "**fix-later, nit**"),
            ("a nit opening with a hand-written nit mark of a retired grade name",
             [nit(2, "**fix-in-maintenance, nit** b")], "APPROVE",
             "comment on scripts/thing.py:2 whose body already opens with the category mark **fix-later, nit**"),
            ("a \"dropped\" of false", [dropped(2, value=False)], "APPROVE",
             "comment on scripts/thing.py:2 whose \"dropped\" is False; give \"dropped\" only as the JSON value "
             "true, on a finding your seat-brief drops, and delete the \"dropped\" key from any other comment"),
            ("a \"dropped\" of the text true", [dropped(2, value="true")], "APPROVE",
             "whose \"dropped\" is 'true'; give \"dropped\" only as the JSON value true"),
            ("a dropped finding with a category", [{**dropped(2), "finding_category": "fix-later"}], "APPROVE",
             "comment on scripts/thing.py:2 with both \"dropped\": true and a \"finding_category\"; a dropped "
             "finding carries no grade, so delete whichever of the two keys does not hold"),
            ("a dropped finding whose category is fix-now", [{**dropped(2), "finding_category": "fix-now"}],
             "REQUEST_CHANGES", "with both \"dropped\": true and a \"finding_category\""),
            ("a \"harm\" other than negligible on a dropped comment", [{**dropped(2), "harm": "repairable"}],
             "APPROVE", "comment on scripts/thing.py:2 whose \"harm\" is 'repairable'; give \"harm\" only as "
             "\"negligible\", on a dropped comment whose finding's harm your seat-brief's question 3, which rates "
             "the harm if the failure happens, rates negligible, and delete the \"harm\" key from any other comment"),
            ("a \"harm\" on a comment that is not dropped",
             [{**finding(2, "fix-later"), "harm": "negligible"}], "APPROVE",
             "comment on scripts/thing.py:2 whose \"harm\" is 'negligible' and that has no \"dropped\": true; "
             "give \"harm\" only as \"negligible\""),
            ("a comment both a nit and dropped", [{**dropped(2), "nit": True}], "APPROVE",
             "comment on scripts/thing.py:2 with both \"nit\": true and \"dropped\": true; the fix-round fixes a "
             "nit, and no one is asked to fix a dropped finding, so delete whichever of the two keys does not hold"),
            ("a finding opening with a hand-written dropped mark",
             [finding(2, "fix-later", "**dropped** b")], "APPROVE",
             "comment on scripts/thing.py:2 whose body already opens with the category mark "
             "**dropped**"),
            ("a finding opening with a hand-written dropped mark, its text on the next line",
             [finding(2, "fix-later", "**dropped**\nb")], "APPROVE",
             "comment on scripts/thing.py:2 whose body already opens with the category mark "
             "**dropped**"),
            ("a finding opening with a hand-written dropped mark of a retired grade name",
             [finding(2, "fix-later", "**fix-in-maintenance, dropped** b")], "APPROVE",
             "comment on scripts/thing.py:2 whose body already opens with the category mark **dropped**"),
            ("a comment with a key other than \"nit\" beside its category", [{**finding(2, "fix-later"), "note": "x"}],
             "APPROVE", "and either a \"finding_category\" with an optional \"nit\": true, or "
                        "\"dropped\": true with, when the harm is negligible, \"harm\": \"negligible\", with no "
                        "other keys")):
        result = run_program(scratch, review(verdict, comments=comments),
                             arguments=MERGE_LANE_ARGUMENTS)
        check(f"merge-lane-2's file with {name} exits 2, says why, calls no gh, and says to fix "
              "the file rather than blame a reviewer's run",
              result.code == 2 and reason in result.stderr and "review not posted" in result.stderr
              and "fix it and run the same command again" in result.stderr
              and "headless-run" not in result.stderr and not result.calls, result.detail)
    result = run_program(scratch, review("APPROVE", comments=[
        {"path": "scripts/thing.py", "line": 2, "body": "b", "nit": True}]))
    check("a mac-claude file whose comment carries \"nit\" is refused, since only merge-lane-2's file may",
          result.code == 2 and "a text \"body\", with no other keys" in result.stderr
          and not result.calls, result.detail)
    result = run_program(scratch, review("APPROVE", comments=[finding(2, "fix-later")]))
    check("a mac-claude file whose comments carry a category is refused, since the Claude "
          "reviewer's comments have exactly path, line and body",
          result.code == 2 and "a text \"body\", with no other keys" in result.stderr
          and not result.calls, result.detail)

    result = run_program(scratch, review("APPROVE"), arguments=MERGE_LANE_ARGUMENTS,
                         merge_token=None)
    check("--github-account ned-review-merge with no merge account token file exits 2 before any "
          "gh call", result.code == 2 and "could not read the merge account's token"
          in result.stderr and "review not posted" in result.stderr and not result.calls,
          result.detail)
    result = run_program(scratch, review("APPROVE"), arguments=MERGE_LANE_ARGUMENTS,
                         merge_token="")
    check("--github-account ned-review-merge with an empty merge account token file exits 2 "
          "before any gh call", result.code == 2 and "is empty" in result.stderr
          and not result.calls, result.detail)
    result = run_program(scratch, review("APPROVE"), arguments=MERGE_LANE_ARGUMENTS,
                         FAKE_GH_FAILS="post")
    check("a failed post as ned-review-merge gives the command that lists ned-review-merge's "
          "reviews on the nn-head-commit",
          result.code == 2 and "list ned-review-merge's reviews" in result.stderr
          and '.user.login == "ned-review-merge"' in result.stderr, result.detail)
    result = run_program(scratch, review("APPROVE"), arguments=(
        "--pull-request", "7", "--head-commit", HEAD, "--github-account", "someone-else"))
    check("a --github-account other than mac-claude and ned-review-merge exits 2 and calls no gh",
          result.code == 2 and "--github-account" in result.stderr and not result.calls,
          result.detail)

    fix_round = load_fix_round_program()
    found = fix_round_blocking_findings(fix_round, [merge_lane_posted])
    check("round trip: the fix-round program reads the two posted fix-now comments, and "
          "the posted count agrees with them",
          isinstance(found, list) and [item["line"] for item in found] == [2, 4], str(found))
    mac_claude = run_program(scratch, review("APPROVE", comments=[
        {"path": "scripts/thing.py", "line": 3, "body": "A remark."}]))
    found = fix_round_blocking_findings(fix_round, [merge_lane_posted, mac_claude.posted])
    check("round trip: a mac-claude review of the same head with no count beside it leaves the "
          "fix-round program's count check passing",
          isinstance(found, list) and [item["line"] for item in found] == [2, 4], str(found))
    approving = run_program(scratch, review("APPROVE", comments=[finding(3, "fix-later")]),
                            arguments=MERGE_LANE_ARGUMENTS)
    found = fix_round_blocking_findings(fix_round, [merge_lane_posted, approving.posted])
    check("round trip: a merge-lane-2 review of the same head with nothing fix-now states "
          "no count, so the fix-round program's count check still passes",
          isinstance(found, list) and [item["line"] for item in found] == [2, 4]
          and fix_round.BLOCKING_COUNT_PATTERN.search(approving.posted["body"]) is None,
          f"{found}\n{approving.detail}")
    graded = run_program(scratch, review("REQUEST_CHANGES", comments=[
        finding(2, "fix-now"), finding(3, "fix-later", "A Blocks finding graded down.")]),
        arguments=MERGE_LANE_ARGUMENTS)
    reviewer_blocks = {"body": "COMMENT", "comments": [
        {"path": "scripts/thing.py", "line": 3, "body": "**Blocks** A Blocks finding graded down."}]}
    found = fix_round_blocking_findings(fix_round, [graded.posted, reviewer_blocks],
                                        ["ned-review-merge", "mac-claude"])
    check("round trip: a commissioned reviewer's Blocks finding that merge-lane-2's categorized "
          "review grades fix-later does not block; only merge-lane-2's fix-now one does",
          isinstance(found, list) and [item["line"] for item in found] == [2],
          f"{found}\n{graded.detail}")
    second_part = run_program(scratch, review("REQUEST_CHANGES", comments=[
        finding(1, "fix-now")]), arguments=MERGE_LANE_ARGUMENTS)
    found = fix_round_blocking_findings(fix_round, [merge_lane_posted, second_part.posted,
                                                    reviewer_blocks],
                                        ["ned-review-merge", "ned-review-merge", "mac-claude"])
    check("round trip: the fix-now comments of both parts of a split merge-lane-2 review "
          "block, and the commissioned reviewer's Blocks finding they leave out does not",
          isinstance(found, list) and [item["line"] for item in found] == [2, 4, 1],
          f"{found}\n{second_part.detail}")
    addendum = {"body": "COMMENT\n\nOne more blocker on the same head.", "comments": [
        {"path": "scripts/thing.py", "line": 5, "body": "**Blocks** A blocker added later."}]}
    found = fix_round_blocking_findings(fix_round, [graded.posted, addendum, reviewer_blocks],
                                        ["ned-review-merge", "ned-review-merge", "mac-claude"])
    check("round trip: a later merge-lane-2 review of the same head with a Blocks comment and no "
          "count still blocks beside the counted review, while the commissioned reviewer's "
          "graded-down Blocks finding does not",
          isinstance(found, list) and [item["line"] for item in found] == [2, 5],
          f"{found}\n{graded.detail}")
    count_only = {"body": "REQUEST_CHANGES\n\n**Blocking: 1**\n\nSee the reviewer's Blocks.",
                  "comments": []}
    found = fix_round_blocking_findings(fix_round, [count_only, reviewer_blocks],
                                        ["ned-review-merge", "mac-claude"])
    check("round trip: a merge-lane-2 review that marks nothing of its own leaves the "
          "commissioned reviewer's Blocks finding blocking",
          isinstance(found, list) and [item["line"] for item in found] == [3], str(found))
    lane_uncounted = {"body": "REQUEST_CHANGES\n\nA blocker of merge-lane-2's own.", "comments": [
        {"path": "scripts/thing.py", "line": 6, "body": "**Blocks** A blocker of merge-lane-2's own."}]}
    reviewer_counted = {"body": "COMMENT\n\n**Blocking: 1**\n\nOne blocker.", "comments": [
        {"path": "scripts/thing.py", "line": 3, "body": "**Blocks** A Blocks finding graded down."}]}
    found = fix_round_blocking_findings(fix_round, [lane_uncounted, reviewer_counted],
                                        ["ned-review-merge", "mac-claude"])
    check("round trip: a Blocking count in a commissioned reviewer's review does not make the "
          "round graded, so that reviewer's Blocks finding still blocks beside merge-lane-2's "
          "uncounted one",
          isinstance(found, list) and sorted(item["line"] for item in found) == [3, 6], str(found))
    duplicated = run_program(scratch, review("REQUEST_CHANGES", comments=[
        finding(2, "fix-now"), finding(2, "fix-now"), finding(3, "fix-later"),
        finding(3, "fix-later")]), arguments=MERGE_LANE_ARGUMENTS)
    check("two fix-now comments with the same path, line and body are posted once and "
          "counted once, as are two equal fix-later ones",
          duplicated.code == 0 and duplicated.posted is not None
          and duplicated.posted["body"].startswith("REQUEST_CHANGES\n\n**Blocking: 1**\n\n")
          and [comment["line"] for comment in duplicated.posted["comments"]] == [2, 3],
          duplicated.detail)
    found = fix_round_blocking_findings(fix_round, [duplicated.posted])
    check("round trip: the fix-round program's count check passes on that review",
          isinstance(found, list) and [item["line"] for item in found] == [2], str(found))
    moved = run_program(scratch, review("REQUEST_CHANGES", comments=[
        finding(2, "fix-now"),
        {"path": "scripts/other.py", "line": 1, "body": "Outside.", "finding_category": "fix-now"}]),
        arguments=MERGE_LANE_ARGUMENTS)
    found = fix_round_blocking_findings(fix_round, [moved.posted])
    check("round trip: a fix-now comment moved into the body counts in the posted count, "
          "and the fix-round program briefs it beside the inline one",
          isinstance(found, list) and moved.posted["body"].startswith("REQUEST_CHANGES\n\n**Blocking: 2**\n\n")
          and [(item["path"], item["line"], item["body"]) for item in found]
          == [("scripts/thing.py", 2, "**Blocks** Finding on line 2."), ("scripts/other.py", 1, "**Blocks** Outside.")],
          f"{found}\n{moved.detail}")

    marks = [load_posting_program().review_comment_opening_mark_for_finding_category("fix-later"),
             load_posting_program().review_comment_opening_mark_for_finding_category("fix-later", True),
             load_posting_program().review_comment_opening_mark_for_finding_category(None, dropped=True)]
    check("neither the fix-later mark, nor the nit mark, nor the dropped mark matches the fix-round program's "
          "blocking mark, so the fix-round program never reads a non-blocking finding as blocking",
          marks == ["**fix-later** ", "**fix-later, nit** ", "**dropped** "] and not any(
              fix_round.BLOCKING_MARKER_PATTERN.search(mark + "A finding.") for mark in marks), str(marks))
    retired = [load_posting_program().finding_category_and_text_read_from_review_comment_opening_mark(body)
               for body in ("**fix-next** a", "**fix-in-maintenance** b", "**file-for-later** c",
                            "**fix-in-maintenance, nit** d", "**fix-in-maintenance, dropped** e")]
    check("a mark of a retired grade name, on a review posted before the two grades, reads as fix-later, its nit "
          "mark as a fix-later nit and its dropped mark as dropped",
          retired == [("fix-later", "a", False, False), ("fix-later", "b", False, False),
                      ("fix-later", "c", False, False), ("fix-later", "d", True, False),
                      ("fix-later", "e", False, True)], str(retired))

    with_nit = run_program(scratch, review("REQUEST_CHANGES", comments=[
        finding(2, "fix-now"), nit(3, "A misspelt name."), finding(4, "fix-later")]),
        arguments=MERGE_LANE_ARGUMENTS)
    check("a nit is posted opening with the nit mark and no nit key, a fix-later finding without the "
          "key keeps its plain mark, and the nit is not counted as blocking",
          with_nit.code == 0 and with_nit.posted is not None
          and with_nit.posted["body"].startswith("REQUEST_CHANGES\n\n**Blocking: 1**\n\n")
          and with_nit.posted["comments"] == [
              {"path": "scripts/thing.py", "line": 2, "body": "**Blocks** Finding on line 2."},
              {"path": "scripts/thing.py", "line": 3, "body": "**fix-later, nit** A misspelt name."},
              {"path": "scripts/thing.py", "line": 4, "body": "**fix-later** Finding on line 4."}],
          with_nit.detail)
    posting = load_posting_program()
    read_back = [posting.finding_category_and_text_read_from_review_comment_opening_mark(comment["body"])
                 for comment in with_nit.posted["comments"]]
    check("the read-back reads the nit mark as fix-later with nit set, and every other mark with nit unset",
          read_back == [("fix-now", "Finding on line 2.", False, False),
                        ("fix-later", "A misspelt name.", True, False),
                        ("fix-later", "Finding on line 4.", False, False)], str(read_back))
    with_dropped = run_program(scratch, review("APPROVE", comments=[
        dropped(3, "A failure that never happens."), finding(4, "fix-later"), finding(5, "fix-later")]),
        arguments=MERGE_LANE_ARGUMENTS)
    check("a dropped finding is posted opening with the dropped mark and no dropped key, beside a "
          "fix-later finding with its plain mark",
          with_dropped.code == 0 and with_dropped.posted is not None
          and with_dropped.posted["comments"][:2] == [
              {"path": "scripts/thing.py", "line": 3,
               "body": "**dropped** A failure that never happens."},
              {"path": "scripts/thing.py", "line": 4, "body": "**fix-later** Finding on line 4."}],
          with_dropped.detail)
    dropped_read_back = ([posting.finding_category_and_text_read_from_review_comment_opening_mark(comment["body"])
                          for comment in with_dropped.posted["comments"]] if with_dropped.posted else None)
    check("the read-back reads the dropped mark as fix-later with dropped set, and the plain mark with "
          "dropped unset",
          dropped_read_back is not None and dropped_read_back[:2] == [
              ("fix-later", "A failure that never happens.", False, True),
              ("fix-later", "Finding on line 4.", False, False)], str(dropped_read_back))
    if with_dropped.posted:
        code, out, err = follow_up_block_from_posted_reviews([with_dropped.posted])
    else:
        code, out, err = None, "", "not posted"
    check("round trip: the follow-up program leaves a dropped finding out of the block and keeps the "
          "two fix-later findings beside it",
          code == 0 and "A failure that never happens" not in out
          and "1. fix-later: `scripts/thing.py:4`: Finding on line 4." in out
          and "2. fix-later: `scripts/thing.py:5`: Finding on line 5." in out, f"{code}\n{out}\n{err}")
    listed = run_program(scratch, review("APPROVE", comments=[finding(3, "fix-later", "Wrong check.")]),
                         arguments=MERGE_LANE_ARGUMENTS)
    dropped_later = run_program(scratch, review("APPROVE", comments=[dropped(3, "Wrong check.")]),
                                arguments=MERGE_LANE_ARGUMENTS)
    if listed.posted and dropped_later.posted:
        code, out, err = follow_up_block_from_posted_reviews([listed.posted, dropped_later.posted])
    else:
        code, out, err = None, "", f"not posted\n{listed.detail}\n{dropped_later.detail}"
    check("round trip: a later review that drops an earlier review's fix-later finding, same line and "
          "text, leaves it out of the block",
          code == 0 and "Wrong check" not in out, f"{code}\n{out}\n{err}")
    found = fix_round_blocking_findings(fix_round, [with_nit.posted])
    reviews = [{"id": 1, "user": {"login": "ned-review-merge"}, "body": with_nit.posted["body"]},
               {"id": 2, "user": {"login": "mac-claude"}, "body": "COMMENT"}]
    comments_by_id = {1: with_nit.posted["comments"],
                      2: [{"path": "scripts/thing.py", "line": 5, "body": "**fix-later, nit** Not lane's."}]}
    fix_round.gh_json_lines = lambda arguments: comments_by_id[
        int(next(argument for argument in arguments if "/reviews/" in argument).split("/")[-2])]
    fix_later = fix_round.fix_later_findings_of_merge_lane_2_reviews_in_round(7, reviews + [reviews[0]])
    check("round trip: the fix-round program's count check passes beside a nit and a fix-later finding, its "
          "blocking findings leave both out, and it reads both, the nit included, from merge-lane-2's review once, "
          "not from another account's review",
          isinstance(found, list) and [item["line"] for item in found] == [2]
          and [item["line"] for item in fix_later] == [3, 4], f"{found}\n{fix_later}")

    approving_with_nit = run_program(scratch, review("APPROVE", comments=[
        nit(3, "A misspelt name."), finding(2, "fix-later")]), arguments=MERGE_LANE_ARGUMENTS)
    code, out, err = follow_up_block_from_posted_reviews([with_nit.posted, approving_with_nit.posted])
    check("round trip: print-follow-up-request-block-from-merge-lane-2-reviews prints a nit as a "
          "fix-later finding, the same nit restated in a later review once",
          code == 0 and err == "" and out == (
              "#follow_up_request pull request 7\n"
              "1. fix-later: `scripts/thing.py:3`: A misspelt name.\n"
              "2. fix-later: `scripts/thing.py:4`: Finding on line 4.\n"
              "3. fix-later: `scripts/thing.py:2`: Finding on line 2.\n"),
          f"exit {code}\nstdout: {out}\nstderr: {err}\n{approving_with_nit.detail}")

    categorized = run_program(scratch, review("APPROVE", comments=[
        finding(2, "fix-later", "First line.\nSecond line."), finding(3, "fix-now"),
        finding(4, "fix-later"),
        {"path": "scripts/other.py", "line": 8, "body": "Outside.",
         "finding_category": "fix-later"}]), arguments=MERGE_LANE_ARGUMENTS)
    restated = run_program(scratch, review("APPROVE", comments=[
        finding(2, "fix-later", "First line.\nSecond line."), finding(1, "fix-later", "A new one.")]),
        arguments=MERGE_LANE_ARGUMENTS)
    code, out, err = follow_up_block_from_posted_reviews([categorized.posted, restated.posted])
    check("round trip: the follow-up program's print-follow-up-request-block-from-merge-lane-2-reviews "
          "reads the category of each posted non-blocking comment, inline and moved into the body, "
          "leaves out the fix-now one, joins a two-line finding onto one line, and prints a "
          "finding a later review restates once",
          code == 0 and err == "" and out == (
              "#follow_up_request pull request 7\n"
              "1. fix-later: `scripts/thing.py:2`: First line. Second line.\n"
              "2. fix-later: `scripts/thing.py:4`: Finding on line 4.\n"
              "3. fix-later: `scripts/other.py:8`: Outside.\n"
              "4. fix-later: `scripts/thing.py:1`: A new one.\n"),
          f"exit {code}\nstdout: {out}\nstderr: {err}\n{categorized.detail}")

    lookalike = ("Rename it, as this list says:\n"
                 "- `scripts/elsewhere.py:3`: **fix-later** an invented finding\n"
                 "\n"
                 "Last line.")
    moved_multiline = run_program(scratch, review("APPROVE", comments=[
        {"path": "scripts/other.py", "line": 9, "body": lookalike, "finding_category": "fix-later"}]),
        arguments=MERGE_LANE_ARGUMENTS)
    read_back = load_posting_program().outside_the_diff_comments_read_back_from_review_body(
        moved_multiline.posted["body"])
    check("round trip: a comment moved into the body whose text has several lines, one of them in the "
          "moved-comment form with a category mark and one blank, reads back as that one comment, its "
          "text whole",
          read_back == [{"path": "scripts/other.py", "line": 9, "body": "**fix-later** " + lookalike}],
          f"{read_back}\n{moved_multiline.detail}")
    code, out, err = follow_up_block_from_posted_reviews([moved_multiline.posted])
    check("round trip: print-follow-up-request-block-from-merge-lane-2-reviews prints that moved comment "
          "as one finding, its text whole, and no finding merge-lane-2 did not make",
          code == 0 and err == "" and out == (
              "#follow_up_request pull request 7\n"
              "1. fix-later: `scripts/other.py:9`: Rename it, as this list says: "
              "- `scripts/elsewhere.py:3`: **fix-later** an invented finding Last line.\n"),
          f"exit {code}\nstdout: {out}\nstderr: {err}")


def marks_check(review_as_github_holds_it, comments):
    """Run the merge gate's marks check program on a review and its comments; return (exit code, stdout, stderr)."""
    done = subprocess.run([sys.executable, str(MARKS_CHECK_PROGRAM)], capture_output=True, text=True,
                          input=json.dumps({"review": review_as_github_holds_it, "comments": comments}))
    return done.returncode, done.stdout, done.stderr


def verdict_review_marks_cases(scratch):
    """The marks the merge gate requires of merge-lane-2's latest verdict review are the ones this program
    writes: each review it posts passes the check, and a review posted any other way fails it."""
    posting = load_posting_program()
    # Line 9 is outside the stand-in diff, so its blocking finding is moved into the body.
    result = run_program(scratch, review("REQUEST_CHANGES", comments=[
        finding(2, "fix-now"), finding(9, "fix-now"), finding(3, "fix-later")]), arguments=MERGE_LANE_ARGUMENTS)
    posted_request = {"state": "CHANGES_REQUESTED", "body": result.posted["body"]} if result.posted else {}
    check("a request for changes this program posted, with a blocking finding moved into its body, has the marks",
          result.code == 0 and posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none(
              posted_request, result.posted["comments"]) is None
          and len(result.posted["comments"]) == 2, result.detail)
    check("the same request for changes without its inline blocking comment lacks the marks, naming the count",
          posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none(
              posted_request, [comment for comment in result.posted["comments"] if "**Blocks**" not in comment["body"]])
          == "its body states **Blocking: 2**, but 1 of its comments open with **Blocks**"
          if result.posted else False, result.detail)
    check("a request for changes with more blocking comments than its body states lacks the marks, naming the count",
          posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none(
              {"state": "CHANGES_REQUESTED", "body": "REQUEST_CHANGES\n\n**Blocking: 1**\n\nThe review body."},
              [{"body": "**Blocks** One finding."}, {"body": "**Blocks** Another finding."}])
          == "its body states **Blocking: 1**, but 2 of its comments open with **Blocks**")
    result = run_program(scratch, review("APPROVE", comments=[finding(2, "fix-later")]), arguments=MERGE_LANE_ARGUMENTS)
    posted_approval = {"state": "APPROVED", "body": result.posted["body"]} if result.posted else {}
    check("an approval this program posted has the marks",
          result.code == 0 and posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none(posted_approval, []) is None,
          result.detail)
    for body in ("Approved by merge-lane-2 at head 3bf000d", "APPROVE, by merge-lane-2 (ned-review-merge)"):
        check(f"a hand-typed approval opening {body[:20]!r} lacks the marks",
              posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none({"state": "APPROVED", "body": body}, [])
              == "its body does not open with the line APPROVE")
    check("a hand-typed request for changes lacks the marks",
          posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none(
              {"state": "CHANGES_REQUESTED", "body": "REQUEST_CHANGES\n\nOne blocking finding."},
              [{"body": "**Blocks** A finding."}])
          == "its body does not open with the line REQUEST_CHANGES, a blank line and the line **Blocking: N**")
    check("a review without a verdict needs no marks",
          posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none({"state": "COMMENTED", "body": "Read it."}, []) is None)
    # Each of these sorts before "APPROVED", unlike every state GitHub gives a review.
    for given in ({"state": "", "body": "Read it."}, {"state": "APPROVE", "body": "Read it."}, {"body": "Read it."}):
        reason = posting.posted_verdict_review_missing_review_posting_program_marks_reason_or_none(given, [])
        check(f"a review with the state {given.get('state')!r} needs no marks", reason is None, reason)

    code, out, err = marks_check(posted_approval, [])
    check("the marks check program exits 0 on a review with the marks", code == 0 and out == "", (code, out, err))
    code, out, err = marks_check({"state": "APPROVED", "body": "LGTM"}, [])
    check("the marks check program exits 1 on a review without them, printing why",
          code == 1 and out == "its body does not open with the line APPROVE\n", (code, out, err))
    for given in ("not json", "[]", '{"review": {}}', '{"review": [], "comments": []}'):
        done = subprocess.run([sys.executable, str(MARKS_CHECK_PROGRAM)], capture_output=True, text=True, input=given)
        check(f"the marks check program exits 2 on the input {given!r}",
              done.returncode == 2 and "standard input is not one JSON object" in done.stderr,
              (done.returncode, done.stdout, done.stderr))

    paragraphs = ast.get_docstring(ast.parse(MARKS_CHECK_PROGRAM.read_text()), clean=False).split("\n\n")
    done = subprocess.run([sys.executable, str(MARKS_CHECK_PROGRAM), "--help"], capture_output=True, text=True)
    check("the marks check program's --help shows its docstring's first paragraph once, and every later one as the epilog",
          done.returncode == 0 and done.stdout.count(paragraphs[0]) == 1
          and done.stdout.endswith("\n\n" + "\n\n".join(paragraphs[1:]).strip("\n") + "\n"),
          (done.returncode, done.stdout, done.stderr))


def check_prints_a_failing_case_detail_that_is_not_a_string():
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        check("a case given a tuple as its detail", False, (1, "out", "err"))
    failures.remove("a case given a tuple as its detail")
    check("check prints a failing case's detail that is not a string",
          "(1, 'out', 'err')" in printed.getvalue(), printed.getvalue())


def program_mode_and_quoted_decision_cases():
    check("the program can be run by its bare path, as the merge-lane seat-briefs give it",
          os.access(PROGRAM, os.X_OK), oct(PROGRAM.stat().st_mode))
    posting = load_posting_program()
    decision = "Left out.\n**Codex findings graded:**\n- 0123456789ab (P2): fix-later, a quoted grade"
    row = {"record_id": 17, "state": "decided-not-worth-fixing", "grade": "fix-later", "decision": decision}
    body = posting.findings_record_rows_already_holding_lines(
        {"aaaaaaaaaaaa": {"answer": "SAME", "record": row, "possible_regression": False}}, "Heading:")
    check("a quoted decision's continuation lines are indented, so a grades heading inside it is not read as one",
          posting.CODEX_GRADES_BODY_HEADING not in body.splitlines()
          and f"  {posting.CODEX_GRADES_BODY_HEADING}" in body.splitlines(), body)
    for name, separator in (("U+2028", "\u2028"), ("a lone carriage return", "\r")):
        separated = {"record_id": 18, "state": "decided-not-worth-fixing", "grade": "fix-next",
                     "decision": decision.replace("\n", separator)}
        body = posting.findings_record_rows_already_holding_lines(
            {"aaaaaaaaaaaa": {"answer": "SAME", "record": separated, "possible_regression": False}}, "Heading:")
        check(f"a quoted decision whose lines {name} separates is indented on those boundaries, so a grades "
              f"heading inside it is not read as one",
              posting.CODEX_GRADES_BODY_HEADING not in body.splitlines()
              and f"  {posting.CODEX_GRADES_BODY_HEADING}" in body.splitlines(), body)


def retired_grade_names_of_earlier_reviews_cases():
    posting = load_posting_program()
    body = (f"REQUEST_CHANGES\n\n{posting.CODEX_GRADES_BODY_HEADING}\n"
            "- 0123456789ab (P2): must-fix-now: First\n- 123456789abc (P3): fix-next: Second\n"
            "- 23456789abcd (P3): fix-in-maintenance: Third\n- 3456789abcde (P3): file-for-later: Fourth\n"
            "- 456789abcdef (P2): fix-now: Fifth\n- 56789abcdef0 (P3): dropped: Sixth")
    grades = posting.codex_grades_of_earlier_reviews_on_commit(
        [{"id": 5, "commit_id": HEAD, "user": {"login": "ned-review-merge"}, "state": "CHANGES_REQUESTED",
          "body": body}], HEAD)
    check("an earlier review's Codex grade of a retired name reads as the grade it maps to, must-fix-now as fix-now "
          "and the other three as fix-later, beside the two grades and dropped",
          {finding: grade for finding, (grade, _review, _rest) in grades.items()}
          == {"0123456789ab": "fix-now", "123456789abc": "fix-later", "23456789abcd": "fix-later",
              "3456789abcde": "fix-later", "456789abcdef": "fix-now", "56789abcdef0": "dropped"}, str(grades))


def main():
    check_prints_a_failing_case_detail_that_is_not_a_string()
    program_mode_and_quoted_decision_cases()
    retired_grade_names_of_earlier_reviews_cases()
    scratch = Path(tempfile.mkdtemp(prefix="reviewer-review-post-test-")).resolve()
    try:
        merge_lane_cases(scratch)
        codex_finding_grade_cases(scratch)
        earlier_review_grade_cases(scratch)
        findings_record_cases(scratch)
        finding_fact_line_count_cases(scratch)
        merge_account_comment_review_cases(scratch)
        mac_claude_verdict_review_cases(scratch)
        verdict_review_marks_cases(scratch)
        comment = {"path": "scripts/thing.py", "line": 3, "body": "A finding."}
        result = run_program(scratch, review("APPROVE", comments=[comment]),
                             FAKE_GH_AUTHOR="ned-review-merge")
        check("an approval on a pull request ned-review-merge opened is posted with event "
              "APPROVE, on the nn-head-commit, with the verdict as the body's first line and the "
              "inline comments", result.code == 0 and result.posted == {
                  "commit_id": HEAD, "event": "APPROVE",
                  "body": "APPROVE\n\nThe review body.", "comments": [comment]}, result.detail)
        check("every gh call uses mac-claude's token from its token file",
              len(result.calls) == 4 and all(call["token"] == TOKEN for call in result.calls),
              result.detail)
        check("the review is read back by the id the post returned",
              result.calls[-1]["arguments"] == ["api", "repos/nedsnodes/nedsnodes/pulls/7/reviews/42"]
              if result.calls else False, result.detail)
        check("success names the review, the event and the commit, and never prints the token",
              "review 42 posted on pull request 7 by mac-claude as APPROVE" in result.stdout
              and HEAD in result.stdout and TOKEN not in result.stdout + result.stderr,
              result.detail)
        check("when no comment moved into the body, the success line says nothing of moving",
              "moved" not in result.stdout, result.detail)

        result = run_program(scratch, review("REQUEST_CHANGES"))
        check("a request for changes on a pull request another account opened is posted with "
              "event COMMENT and REQUEST_CHANGES as the body's first line",
              result.code == 0 and result.posted is not None
              and result.posted["event"] == "COMMENT"
              and result.posted["body"] == "REQUEST_CHANGES\n\nThe review body."
              and result.posted["comments"] == [], result.detail)

        result = run_program(scratch, review("APPROVE"), FAKE_GH_AUTHOR="ubuntu-claude")
        check("an approval on a pull request opened by an account whose name sorts after "
              "ned-review-merge is posted with event COMMENT", result.code == 0
              and result.posted is not None and result.posted["event"] == "COMMENT", result.detail)

        result = run_program(scratch, review("REQUEST_CHANGES"), FAKE_GH_AUTHOR="ned-review-merge")
        check("a request for changes on a pull request ned-review-merge opened is posted with "
              "event REQUEST_CHANGES", result.code == 0 and result.posted is not None
              and result.posted["event"] == "REQUEST_CHANGES", result.detail)

        result = run_program(scratch, review("APPROVE"), FAKE_GH_READ_BACK_STATE="PENDING")
        check("a read-back state other than the event's exits 2 and names the state",
              result.code == 2 and "state is 'PENDING', not 'COMMENTED'" in result.stderr
              and "was posted" in result.stderr and "Do not post the review again" in result.stderr,
              result.detail)

        result = run_program(scratch, review("APPROVE"), FAKE_GH_READ_BACK_COMMIT="f" * 40)
        check("a read-back commit other than the nn-head-commit exits 2 and names the commit",
              result.code == 2 and f"commit_id is '{'f' * 40}', not '{HEAD}'" in result.stderr,
              result.detail)

        result = run_program(scratch, review("APPROVE"), FAKE_GH_READ_BACK_COMMIT="0" * 40)
        check("a read-back commit that sorts before the nn-head-commit exits 2 and names the commit",
              result.code == 2 and f"commit_id is '{'0' * 40}', not '{HEAD}'" in result.stderr,
              result.detail)

        for missing, arguments in (("--pull-request", ("--head-commit", HEAD)),
                                   ("--head-commit", ("--pull-request", "7"))):
            result = run_program(scratch, review("APPROVE"), arguments=arguments)
            check(f"a command without {missing} exits 2, names the option, and calls no gh",
                  result.code == 2 and missing in result.stderr and not result.calls, result.detail)

        result = run_program(scratch, None)
        check("a missing review file exits 2 before any gh call",
              result.code == 2 and "could not be read" in result.stderr and not result.calls,
              result.detail)
        for name, text, reason in (
                ("a COULD_NOT_REVIEW verdict", review("COULD_NOT_REVIEW"),
                 "has the verdict 'COULD_NOT_REVIEW'"),
                ("a verdict that is not one of the schema's", review("MAYBE"), "'MAYBE'"),
                ("text that is not JSON", "#approve\nThe review body.", "is not JSON"),
                ("a JSON object with a key other than verdict, body and comments",
                 json.dumps({"verdict": "APPROVE", "body": "b", "comments": [], "event": "APPROVE"}),
                 "exactly \"verdict\""),
                ("a reviewer's answer that still carries its note",
                 json.dumps({"verdict": "APPROVE", "body": "b", "comments": [], "note": "n"}),
                 "exactly \"verdict\""),
                ("a JSON object without comments",
                 json.dumps({"verdict": "APPROVE", "body": "b"}), "exactly \"verdict\""),
                ("an empty body", review("APPROVE", body=" "), "no \"body\" text"),
                ("a comment without a line", review("APPROVE", comments=[{"path": "p", "body": "b"}]),
                 "a number \"line\""),
                ("a comment whose line is true", review("APPROVE", comments=[
                    {"path": "p", "line": True, "body": "b"}]), "a number \"line\"")):
            result = run_program(scratch, text)
            check(f"a review file with {name} exits 2, says why, calls no gh, and says not to run the "
                  "reviewer's run again, since it should have refused the file",
                  result.code == 2 and reason in result.stderr and "review not posted" in result.stderr
                  and "should have refused this file" in result.stderr
                  and "fix it and run the same command again" not in result.stderr
                  and not result.calls, result.detail)

        result = run_program(scratch, review("APPROVE"), token=None)
        check("a missing token file exits 2 before any gh call",
              result.code == 2 and "could not read mac-claude's token" in result.stderr
              and not result.calls, result.detail)
        result = run_program(scratch, review("APPROVE"), token="")
        check("an empty token file exits 2 before any gh call",
              result.code == 2 and "is empty" in result.stderr and not result.calls, result.detail)

        result = run_program(scratch, review("APPROVE"), FAKE_GH_FAILS="author")
        check("a failed author lookup exits 2, says the review was not posted, names gh's "
              "error, and posts nothing", result.code == 2
              and "review not posted: reading the pull request's author failed: gh exited 1: "
              "gh: HTTP 502" in result.stderr and result.posted is None, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_FAILS="files")
        check("a failed read of the pull request's diff exits 2, says the review was not "
              "posted, names gh's error, and posts nothing", result.code == 2
              and "review not posted: reading the pull request's diff failed: gh exited 1: "
              "gh: HTTP 502" in result.stderr and result.posted is None, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_FILES=json.dumps([{"a": 1}]))
        check("a pull request files reply in an unexpected shape exits 2 and posts nothing",
              result.code == 2 and "reading the pull request's diff failed: GitHub's reply was "
              "not in the expected shape" in result.stderr and result.posted is None, result.detail)

        inside = {"path": "scripts/thing.py", "line": 4, "body": "On a context line."}
        outside_line = {"path": "scripts/thing.py", "line": 9, "body": "Below the hunk."}
        outside_file = {"path": "scripts/other.py", "line": 1, "body": "In a file the diff lacks."}
        binary = {"path": "image.png", "line": 1, "body": "On a binary file."}
        result = run_program(
            scratch, review("REQUEST_CHANGES", comments=[inside, outside_line, outside_file, binary]),
            FAKE_GH_FILES=json.dumps([[{"filename": "scripts/thing.py",
                                        "patch": "@@ -1,2 +1,4 @@\n a\n+b\n+c\n d"}],
                                      [{"filename": "image.png"}]]))
        check("comments on lines, files and binary files outside the diff move into the body "
              "under a heading, a comment on a context line stays inline, and pages are joined",
              result.code == 0 and result.posted is not None
              and result.posted["comments"] == [inside]
              and result.posted["body"] == (
                  "REQUEST_CHANGES\n\nThe review body.\n\n"
                  "Comments on lines outside this pull request's diff:\n"
                  "- `scripts/thing.py:9`: Below the hunk.\n"
                  "- `scripts/other.py:1`: In a file the diff lacks.\n"
                  "- `image.png:1`: On a binary file."), result.detail)
        check("the success line says how many comments moved into the body",
              result.stdout.rstrip("\n").endswith("; 3 comment(s) moved into the body"),
              result.detail)
        removed = {"path": "scripts/thing.py", "line": 2, "body": "On the old side only."}
        result = run_program(
            scratch, review("APPROVE", comments=[removed]),
            FAKE_GH_FILES=json.dumps([[{"filename": "scripts/thing.py",
                                        "patch": "@@ -1,3 +1,1 @@\n a\n-gone\n-also"}]]))
        check("a removed line does not count as a new-side line",
              result.code == 0 and result.posted is not None and result.posted["comments"] == []
              and "`scripts/thing.py:2`" in result.posted["body"], result.detail)
        second_hunk = {"path": "scripts/thing.py", "line": 21, "body": "In the second hunk."}
        between = {"path": "scripts/thing.py", "line": 4, "body": "Between the hunks."}
        result = run_program(
            scratch, review("APPROVE", comments=[second_hunk, between]),
            FAKE_GH_FILES=json.dumps([[{"filename": "scripts/thing.py",
                                        "patch": "@@ -1,1 +1,2 @@\n a\n+b\n"
                                                 "@@ -19,2 +20,3 @@\n x\n+y\n z"}]]))
        check("each hunk header restarts the line count: a comment in the second hunk stays "
              "inline, and one between the hunks moves into the body",
              result.code == 0 and result.posted is not None
              and result.posted["comments"] == [second_hunk]
              and "`scripts/thing.py:4`: Between the hunks." in result.posted["body"],
              result.detail)
        files_call = [call for call in result.calls if "/files" in " ".join(call["arguments"])]
        check("the pull request's files are read every page at once",
              bool(files_call) and files_call[0]["arguments"][:3] == ["api", "--paginate", "--slurp"],
              result.detail)

        result = run_program(scratch, review("APPROVE"), FAKE_GH_FAILS="post")
        check("a failed post exits 2, says the review may be posted, names gh's error, and "
              "gives the command that lists mac-claude's reviews on the nn-head-commit",
              result.code == 2
              and "review may or may not be posted: posting the review failed: gh exited 1: "
              "gh: HTTP 502" in result.stderr
              and "Before running this command again, list mac-claude's reviews" in result.stderr
              and "gh api --paginate 'repos/nedsnodes/nedsnodes/pulls/7/reviews'" in result.stderr
              and f'.commit_id == "{HEAD}"' in result.stderr, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_FAILS="read-back")
        check("a failed read-back exits 2, says review 42 was posted, and names gh's error",
              result.code == 2 and "review 42 was posted, but reading it back failed: "
              "gh exited 1: gh: HTTP 502" in result.stderr, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_KILLED="author")
        check("an author lookup whose gh is killed by a signal after printing its reply exits 2 "
              "and posts nothing", result.code == 2
              and "review not posted: reading the pull request's author failed: gh exited -15"
              in result.stderr and result.posted is None, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_POST_REPLY="{}")
        check("a post reply without a review id exits 2 and says the review may be posted",
              result.code == 2 and "review may or may not be posted: posting the review failed: "
              "GitHub's reply was not in the expected shape: KeyError: 'id'" in result.stderr, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_POST_REPLY="not json")
        check("a post reply that is not JSON exits 2 and says the review may be posted",
              result.code == 2 and "review may or may not be posted: posting the review failed: gh "
              "printed no JSON" in result.stderr, result.detail)
        result = run_program(scratch, review("APPROVE"), FAKE_GH_READ_BACK_REPLY="[]")
        check("a read-back reply that is not an object exits 2 and says review 42 was posted",
              result.code == 2 and "review 42 was posted, but reading it back failed: GitHub's "
              "reply was not in the expected shape: AttributeError" in result.stderr, result.detail)

        for signal_number in (signal.SIGINT, signal.SIGTERM):
            name = signal.Signals(signal_number).name
            result = run_program(scratch, review("APPROVE"), interrupt=signal_number,
                                 FAKE_GH_HANGS="post")
            check(f"{name} during the post kills gh, exits 2, says the review may or may not be "
                  f"posted, and gives the command that lists mac-claude's reviews on the head "
                  f"commit",
                  result.code == 2 and not result.gh_left_running
                  and "review may or may not be posted: posting the review failed: this command "
                  "was interrupted" in result.stderr
                  and "gh api --paginate 'repos/nedsnodes/nedsnodes/pulls/7/reviews'"
                  in result.stderr and f'.commit_id == "{HEAD}"' in result.stderr, result.detail)
            result = run_program(scratch, review("APPROVE"), interrupt=signal_number,
                                 FAKE_GH_HANGS="read-back")
            check(f"{name} between the post and the end of the read-back kills gh, exits 2, and "
                  f"says review 42 was posted and not to post it again",
                  result.code == 2 and not result.gh_left_running
                  and "review 42 was posted, but reading it back failed: this command was "
                  "interrupted" in result.stderr
                  and "Do not post the review again: it is on the pull request." in result.stderr,
                  result.detail)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    if failures:
        print(f"\n{len(failures)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
