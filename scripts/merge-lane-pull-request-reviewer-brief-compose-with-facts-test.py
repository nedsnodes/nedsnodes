#!/usr/bin/env python3
"""Tests for merge-lane-pull-request-reviewer-brief-compose-with-facts.py.

Runs the program against real git in a scratch repository that serves as
--review-tools-worktree-at-main: main, a first nn-head-commit and a fix-round nn-head-commit, with a
copy of this directory's compose-pull-request-reviewer-brief.py and an
instructions file committed on main. wt/pr7-merged is a worktree of that
repository. The reviewer's scratch directories are made in their own directory
of the scratch, in place of the default parent outside the log-store. The program runs with GIT_DIR pointing at a directory that does
not exist, so a case passes only if the program drops it. A stand-in for gh
on PATH serves the pull request's closing issues and description and the timelines of
the pull request and the issues it closes from routes each case arranges, and logs each call with the GH_TOKEN it saw;
a stand-in for the follow-up request program, committed on main, does the same for the
follow-up request blocks; HOME is a scratch directory holding the merge account's token file.

Run: python3 scripts/merge-lane-pull-request-reviewer-brief-compose-with-facts-test.py
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name(
        "git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM = Path(__file__).with_name("merge-lane-pull-request-reviewer-brief-compose-with-facts.py")
COMPOSER = Path(__file__).with_name("compose-pull-request-reviewer-brief.py")
GIT_ENVIRONMENT = {
    **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}
STANDING_TEXT = "Review pull request <N>.\n<<PR-REVIEWER-INSTRUCTIONS>>\nEnd of standing text.\n"
INSTRUCTIONS = "The reviewing instructions.\n"
ADDENDUM = "The ned-box addendum.\n"
DESCRIPTION = "The author's description.\n\n#no_defect_fixed\n"

TEST_TOKEN = "brief-compose-test-token-not-a-credential"
GH_STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
argv = sys.argv[1:]
with open(os.environ["BRIEF_COMPOSE_TEST_GH_CALL_LOG"], "a") as log:
    log.write(json.dumps({"argv": argv, "gh_token": os.environ.get("GH_TOKEN")}) + "\n")
routes = json.load(open(os.environ["BRIEF_COMPOSE_TEST_GH_ROUTES"]))
if argv[:2] == ["pr", "view"]:
    route = routes.get("closing")
elif argv[:3] == ["api", "--paginate", "--slurp"]:
    timelines = routes.get("timeline", {})
    route = timelines.get(argv[3], timelines.get("*"))
else:
    route = None
if isinstance(route, list):
    # Successive identical calls get successive responses, the last one repeating.
    with open(os.environ["BRIEF_COMPOSE_TEST_GH_CALL_LOG"]) as log:
        earlier = sum(1 for line in log if json.loads(line)["argv"] == argv) - 1
    route = route[min(earlier, len(route) - 1)]
if route is None:
    sys.stderr.write("brief-compose-test stand-in: unarranged gh call %r\n" % (argv,))
    sys.exit(97)
sys.stdout.write(route.get("stdout", ""))
sys.stderr.write(route.get("stderr", ""))
sys.exit(route.get("exit", 0))
'''


FOLLOW_UP_REQUEST_PROGRAM_STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
argv = sys.argv[1:]
with open(os.environ["BRIEF_COMPOSE_TEST_FOLLOW_UP_CALL_LOG"], "a") as log:
    log.write(json.dumps({"argv": argv, "gh_token": os.environ.get("GH_TOKEN")}) + "\n")
route = json.load(open(os.environ["BRIEF_COMPOSE_TEST_FOLLOW_UP_ROUTES"])).get(argv[0])
if route is None:
    sys.stderr.write("brief-compose-test follow-up stand-in: unarranged call %r\n" % (argv,))
    sys.exit(97)
sys.stdout.write(route.get("stdout", ""))
sys.stderr.write(route.get("stderr", ""))
sys.exit(route.get("exit", 0))
'''
FOLLOW_UP_REQUEST_PROGRAM_PATH = "scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py"


def closing_route(closing_issues=(), body=DESCRIPTION):
    return {"stdout": json.dumps({"closingIssuesReferences": list(closing_issues), "body": body})}


def timeline_path(number):
    return f"repos/nedsnodes/nedsnodes/issues/{number}/timeline"


QUIET_GH_ROUTES = {"closing": closing_route(), "timeline": {"*": {"stdout": "[[]]"}}}

failures = []


def review_worktrees_directory(helpers):
    return helpers.parent / f"{helpers.name}-review-worktrees"


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("      " + detail.replace("\n", "\n      "))


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True,
                          text=True, check=True, env=GIT_ENVIRONMENT).stdout.strip()


def commit_file(repository, path, text, message):
    (repository / path).parent.mkdir(parents=True, exist_ok=True)
    (repository / path).write_text(text)
    git(repository, "add", path)
    git(repository, "commit", "-q", "-m", message)
    return git(repository, "rev-parse", "HEAD")


def run_program(scratch, helpers, specs, *extra, gh_routes=None, token=TEST_TOKEN, follow_up_routes=None,
                environment_changes=None):
    specs_file = scratch / "brief-specs.json"
    specs_file.write_text(json.dumps(specs))
    stand_in_directory = scratch / "gh-stand-in"
    stand_in_directory.mkdir(exist_ok=True)
    (stand_in_directory / "gh").write_text(GH_STAND_IN)
    (stand_in_directory / "gh").chmod(0o755)
    (scratch / "gh-routes.json").write_text(json.dumps(QUIET_GH_ROUTES if gh_routes is None else gh_routes))
    (scratch / "gh-calls.jsonl").write_text("")
    (scratch / "follow-up-routes.json").write_text(json.dumps(follow_up_routes or {}))
    (scratch / "follow-up-calls.jsonl").write_text("")
    home = scratch / "home"
    shutil.rmtree(home, ignore_errors=True)
    (home / ".config" / "nedsnodes").mkdir(parents=True)
    if token is not None:
        (home / ".config" / "nedsnodes" / "ned-review-merge.token").write_text(token + "\n")
    return subprocess.run(
        [sys.executable, str(PROGRAM), str(specs_file),
         "--merge-lane-worktrees-and-outputs-directory", str(helpers),
         "--merge-lane-review-worktrees-directory", str(review_worktrees_directory(helpers)),
         "--review-tools-worktree-at-main", str(scratch / "main-checkout"),
         "--brief-file", str(scratch / "standing.md"),
         "--ned-box-reviewer-brief-environment-addendum-file", str(scratch / "addendum.md"),
         "--merge-lane-pull-request-reviewer-scratch-directories-parent-directory", str(scratch / "reviewer-scratch"), *extra],
        capture_output=True, text=True,
        env={**GIT_ENVIRONMENT, "GIT_DIR": str(scratch / "no-such-git-directory"), "HOME": str(home),
             "PATH": f"{stand_in_directory}{os.pathsep}{os.environ['PATH']}",
             "BRIEF_COMPOSE_TEST_GH_ROUTES": str(scratch / "gh-routes.json"),
             "BRIEF_COMPOSE_TEST_GH_CALL_LOG": str(scratch / "gh-calls.jsonl"),
             "BRIEF_COMPOSE_TEST_FOLLOW_UP_ROUTES": str(scratch / "follow-up-routes.json"),
             "BRIEF_COMPOSE_TEST_FOLLOW_UP_CALL_LOG": str(scratch / "follow-up-calls.jsonl"),
             **(environment_changes or {})})


def gh_calls(scratch):
    return [json.loads(line) for line in (scratch / "gh-calls.jsonl").read_text().splitlines()]


def follow_up_calls(scratch):
    return [json.loads(line) for line in (scratch / "follow-up-calls.jsonl").read_text().splitlines()]


ISSUE_THIS_PULL_REQUEST_CLOSES = "https://github.com/nedsnodes/nedsnodes/issues/50"
MERGED_PULL_REQUESTS = [
    {"number": 101, "title": "Kept a workaround", "url": "https://github.com/nedsnodes/nedsnodes/pull/101",
     "body": f"Fixes a hang.\r\n\r\n- #root_cause_not_fixed the harness drops it. #follow_up {ISSUE_THIS_PULL_REQUEST_CLOSES}\r\n"},
    {"number": 102, "title": "Kept another", "url": "https://github.com/nedsnodes/nedsnodes/pull/102",
     "body": "**Root cause not fixed:** the cause stays until https://github.com/NedSchorus/nedschorus/pull/7 merges."},
    {"number": 103, "title": "Links elsewhere", "url": "https://github.com/nedsnodes/nedsnodes/pull/103",
     "body": "#root_cause_not_fixed it stays. #follow_up https://github.com/nedsnodes/nedsnodes/issues/51"},
    {"number": 104, "title": "A root-cause line", "url": "https://github.com/nedsnodes/nedsnodes/pull/104",
     "body": f"#root_cause the hook read a file. See {ISSUE_THIS_PULL_REQUEST_CLOSES}"},
    {"number": 105, "title": "Another repository's issue 50", "url": "https://github.com/nedsnodes/nedsnodes/pull/105",
     "body": "#root_cause_not_fixed it stays. #follow_up https://github.com/cli/cli/issues/50"},
    {"number": 106, "title": "No description", "url": "https://github.com/nedsnodes/nedsnodes/pull/106",
     "body": None},
]
MATCHING_NOT_FIXED_BODY = f"#root_cause_not_fixed it stays. #follow_up {ISSUE_THIS_PULL_REQUEST_CLOSES}"


def cross_reference(number, title, body, merged=True, pull_request=True, repository="nedsnodes/nedsnodes"):
    """A timeline event as GitHub's REST API gives it, for a cross-reference from issue or pull request `number`."""
    source = {"number": number, "title": title, "html_url": f"https://github.com/{repository}/pull/{number}",
              "body": body, "repository": {"full_name": repository}}
    if pull_request:
        source["pull_request"] = {"merged_at": "2026-11-20T10:00:00Z" if merged else None}
    return {"event": "cross-referenced", "source": {"type": "issue", "issue": source}}


def merged_cross_reference(merged):
    return cross_reference(merged["number"], merged["title"], merged["body"])


# Issue 50's timeline in two pages, holding besides the merged pull requests that link to it: an open pull
# request, an issue, another repository's merged pull request, all with a matching not-fixed line, and an event
# that is no cross-reference. Pull request 7's timeline holds the second merged pull request, which links it by
# the old name, and the first one again.
FOLLOW_UP_TIMELINES = {
    timeline_path(50): {"stdout": json.dumps([
        [merged_cross_reference(MERGED_PULL_REQUESTS[0]), {"event": "labeled"},
         cross_reference(107, "Still open", MATCHING_NOT_FIXED_BODY, merged=False)],
        [*(merged_cross_reference(merged) for merged in MERGED_PULL_REQUESTS[2:]),
         cross_reference(108, "An issue", MATCHING_NOT_FIXED_BODY, pull_request=False),
         cross_reference(109, "Elsewhere", MATCHING_NOT_FIXED_BODY, repository="cli/cli")]])},
    timeline_path(7): {"stdout": json.dumps(
        [[merged_cross_reference(MERGED_PULL_REQUESTS[1]), merged_cross_reference(MERGED_PULL_REQUESTS[0])]])},
}
FOLLOW_UP_GH_ROUTES = {
    "closing": closing_route([
        {"number": 50, "url": ISSUE_THIS_PULL_REQUEST_CLOSES,
         "repository": {"name": "nedschorus", "owner": {"login": "nedschorus"}}}]),
    "timeline": FOLLOW_UP_TIMELINES}


def main():
    # Resolved, because macOS's mkdtemp path is a symlink and the program resolves its paths.
    scratch = Path(tempfile.mkdtemp(prefix="merge-lane-brief-compose-test-")).resolve()
    try:
        repository = scratch / "main-checkout"
        subprocess.run(["git", "init", "-q", "-b", "main", str(repository)], check=True,
                       env=GIT_ENVIRONMENT)
        commit_file(repository, "scripts/compose-pull-request-reviewer-brief.py",
                    COMPOSER.read_text(), "composer")
        commit_file(repository, FOLLOW_UP_REQUEST_PROGRAM_PATH, FOLLOW_UP_REQUEST_PROGRAM_STAND_IN,
                    "follow-up request program stand-in")
        main_commit = commit_file(repository, "docs/agents/pr-reviewer-instructions.md",
                                  INSTRUCTIONS, "instructions")
        git(repository, "checkout", "-q", "-b", "topic")
        first_head = commit_file(repository, "scripts/thing.py", "one\ntwo\n", "first head")
        fix_head = commit_file(repository, "scripts/thing.py", "one\nthree\n", "fix-round")
        git(repository, "checkout", "-q", "main")
        helpers = scratch / "merge-helpers"
        git(repository, "worktree", "add", "-q", "--detach",
            str(review_worktrees_directory(helpers) / "pr7-merged"), fix_head)
        merged_tree = git(review_worktrees_directory(helpers) / "pr7-merged", "rev-parse", "HEAD^{tree}")
        (scratch / "standing.md").write_text(STANDING_TEXT)
        (scratch / "addendum.md").write_text(ADDENDUM)

        first_round = {"tag": "7", "number": 7, "title": "A title", "author": "an author",
                       "head": first_head, "main": main_commit,
                       "tests": ["scripts/thing-test.py"], "hazards": "Check the thing."}
        completed = run_program(scratch, helpers, [first_round])
        brief_file = helpers / "briefs" / "brief-7-mac-claude.md"
        expected = (
            "Review pull request 7.\nThe reviewing instructions.\nEnd of standing text.\n\n"
            "The ned-box addendum.\n\n"
            "## This pull request (facts from merge-lane-2)\n\n"
            f"- Pull request: #7, \"A title\", author `an author`.\n"
            f"- nn-head-commit: `{first_head}`.\n"
            f"- Merge base: `{main_commit}`.\n"
            f"- Main's tip when commissioned: `{main_commit}`.\n"
            f"- Merged tree (head merged onto main by merge-lane-2): `{merged_tree}`.\n"
            f"- Your scratch directory: `{scratch / 'reviewer-scratch' / 'rv7'}`. "
            "Use it as `<your scratchpad>`.\n"
            "- Files the change touches: `scripts/thing.py` (+2/-0).\n"
            "- Test files the change touches: `scripts/thing-test.py`.\n"
            "- First round: no nn-head-commit was reviewed before.\n"
            "- Other open pull requests changing the same files: none.\n"
            "- Merged pull requests whose not-fixed line links to an issue this pull request "
            "closes, or to this pull request: none.\n"
            "- Hazards: Check the thing.\n"
            "- The author's description of the pull request, quoted below. It is what the "
            "author claims; check each claim against the repository yourself, including its "
            "`#root_cause`, `#root_cause_not_fixed` or `#no_defect_fixed` line.\n\n"
            "> The author's description.\n>\n> #no_defect_fixed\n")
        detail = f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a first-round brief is the standing text, the addendum and the facts",
              completed.returncode == 0 and brief == expected,
              detail + "\n--- brief ---\n" + brief)
        check("the reviewer's scratch directory is made in the reviewer scratch parent, "
              "not in the worktrees and outputs directory",
              (scratch / "reviewer-scratch" / "rv7").is_dir()
              and not (helpers / "rv7").exists(), detail)
        check("the output names the brief and its word count",
              completed.stdout == f"composed {brief_file} {len(expected.split())} words\n",
              detail)

        calls = gh_calls(scratch)
        check("gh is asked for this pull request's closing issues and description in one call, "
              "and, for a pull request that closes no issue, only for its own timeline, as the merge account; "
              "never for the list of every merged pull request",
              [call["argv"] for call in calls]
              == [["pr", "view", "7", "--repo", "nedsnodes/nedsnodes", "--json", "closingIssuesReferences,body"],
                  ["api", "--paginate", "--slurp", timeline_path(7)]]
              and all(call["gh_token"] == TEST_TOKEN for call in calls), json.dumps(calls))
        check("a description that names no follow-up request runs no follow-up request program",
              not follow_up_calls(scratch), json.dumps(follow_up_calls(scratch)))

        follow_up_description = ("Follow-up to PR #31, from merge-lane-2's `#follow_up_request pull request 31`.\n\n"
                                 "#follow_up_request pull request 4\n\n#no_defect_fixed\n")
        block_31 = "#follow_up_request pull request 31\n1. fix-later: `scripts/a.py:3`: It drops a line.\n"
        follow_up_gh_routes = {**QUIET_GH_ROUTES, "closing": closing_route(body=follow_up_description)}
        completed = run_program(scratch, helpers, [{**first_round, "tag": "12"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"31": {"stdout": block_31}, "4": {"stdout": ""}})
        brief_file = helpers / "briefs" / "brief-12-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        program_line = ("`scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py {n} "
                        "print-follow-up-request-block-from-merge-lane-2-reviews` prints it from merge-lane-2's reviews")
        saved_blocks = repository / ".git" / "pull-request-follow-up-requests"
        not_saved = ("No block the author received is saved at `{path}`, where the author's follow-up request hook "
                     "saves the block merge-lane-2 sends it; an author on the Mac saves it on the Mac")
        not_saved_beside_reprint = not_saved + ", so the block quoted here may not be the one the author received.\n\n"
        expected_follow_up_facts = (
            "- merge-lane-2's follow-up request for pull request #4, which the description names, as "
            + program_line.format(n=4) + ": it printed no finding, so merge-lane-2's reviews of that pull "
            "request hold no non-blocking finding. "
            + not_saved_beside_reprint.format(path=saved_blocks / "pull-request-4-non-blocking-findings.md")
            + "- merge-lane-2's follow-up request for pull request #31, which the description names, as "
            + program_line.format(n=31) + ":\n\n"
            "> #follow_up_request pull request 31\n> 1. fix-later: `scripts/a.py:3`: It drops a line.\n\n"
            + not_saved_beside_reprint.format(path=saved_blocks / "pull-request-31-non-blocking-findings.md")
            + "- Hazards: Check the thing.\n")
        check("the brief gives the follow-up request block of each pull request the description names, "
              "anywhere in it, lowest number first, before the hazards, and says no block the author received is "
              "saved when none is",
              completed.returncode == 0 and expected_follow_up_facts in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")
        calls = follow_up_calls(scratch)
        check("the follow-up request program is run once per named pull request, as the merge account",
              [call["argv"] for call in calls]
              == [["4", "print-follow-up-request-block-from-merge-lane-2-reviews"],
                  ["31", "print-follow-up-request-block-from-merge-lane-2-reviews"]]
              and all(call["gh_token"] == TEST_TOKEN for call in calls), json.dumps(calls))

        completed = run_program(scratch, helpers, [{**first_round, "tag": "13"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {
                                    "exit": 1, "stderr": "ned-review-merge has no approving review of pull request 31\n"}})
        check("the follow-up request program failing without a refusal exits 1, naming its error, and writes no brief",
              completed.returncode == 1 and "brief not composed: StepFailed" in completed.stderr
              and "has no approving review of pull request 31" in completed.stderr
              and not (helpers / "briefs" / "brief-13-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        saved_block_31 = repository / ".git" / "pull-request-follow-up-requests" / \
            "pull-request-31-non-blocking-findings.md"
        refusal = ("REFUSED: ned-review-merge's review 2 of pull request 31 holds 2 fix-later finding(s) on "
                   "scripts/a.py worded as 1 earlier finding(s) but with new Codex finding ids.\n"
                   "Write the block by hand.\n")
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"exit": 1, "stderr": refusal}})
        brief_file = helpers / "briefs" / "brief-14-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a follow-up request program that refuses to print a block puts its refusal in the brief in the "
              "block's place, and the brief is composed",
              completed.returncode == 0
              and ("- merge-lane-2's follow-up request for pull request #31, which the description names: "
                   + program_line.format(n=31).replace(" prints it from merge-lane-2's reviews", "")
                   + " refused to print it from merge-lane-2's reviews, saying:\n\n"
                   "> REFUSED: ned-review-merge's review 2 of pull request 31 holds 2 fix-later finding(s) on "
                   "scripts/a.py worded as 1 earlier finding(s) but with new Codex finding ids.\n"
                   "> Write the block by hand.\n\n"
                   + not_saved.format(path=saved_block_31) + ".\n") in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")

        hand_written_31 = ("#follow_up_request pull request 31\n1. fix-later: `scripts/a.py:3`: It drops a line.\n"
                           "2. fix-later: `scripts/a.py:9`: It drops a second line.\n")
        saved_block_31.parent.mkdir()
        saved_block_31.write_text(hand_written_31)
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14s"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"exit": 1, "stderr": refusal}})
        brief_file = helpers / "briefs" / "brief-14s-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a refused block is quoted with the block the author received, as the author's hook saved it in "
              "the review tools worktree's git common directory",
              completed.returncode == 0
              and ("> Write the block by hand.\n\n"
                   "The block the author received, as the author's follow-up "
                   f"request hook saved it at `{saved_block_31}`:\n\n"
                   "> #follow_up_request pull request 31\n> 1. fix-later: `scripts/a.py:3`: It drops a line.\n"
                   "> 2. fix-later: `scripts/a.py:9`: It drops a second line.\n") in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")

        received_31_fact = ("- merge-lane-2's follow-up request for pull request #31, which the description names. "
                            "The block the author received, as the author's follow-up request hook saved it at "
                            f"`{saved_block_31}`:\n\n"
                            "> #follow_up_request pull request 31\n> 1. fix-later: `scripts/a.py:3`: It drops a line.\n"
                            "> 2. fix-later: `scripts/a.py:9`: It drops a second line.\n\n")
        program_31 = program_line.format(n=31).replace(" prints it from merge-lane-2's reviews", "")
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14m"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"stdout": hand_written_31}})
        brief_file = helpers / "briefs" / "brief-14m-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a saved block the reprint matches is quoted as the block the author received, and the brief says the "
              "reprint has the same findings",
              completed.returncode == 0
              and (received_31_fact + program_31 + " prints the same findings from merge-lane-2's reviews now.\n\n"
                   "- Hazards:") in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")

        reprint_31 = ("#follow_up_request pull request 31\n1. fix-later: `scripts/a.py:3`: It drops a line.\n"
                      "2. fix-now: `scripts/c.py:30`: A reprint whose second finding differs.\n"
                      "3. fix-later: `scripts/d.py:4`: A finding the author never received.\n")
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14d"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"stdout": reprint_31}})
        brief_file = helpers / "briefs" / "brief-14d-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a saved block the reprint differs from is quoted as the block the author received, with the reprint "
              "beside it and each finding that differs named",
              completed.returncode == 0
              and (received_31_fact + program_31 + " prints different findings from merge-lane-2's reviews now, so "
                   "check the author's answers against the saved block above, which is the one the author "
                   "answered:\n\n"
                   "> #follow_up_request pull request 31\n> 1. fix-later: `scripts/a.py:3`: It drops a line.\n"
                   "> 2. fix-now: `scripts/c.py:30`: A reprint whose second finding differs.\n"
                   "> 3. fix-later: `scripts/d.py:4`: A finding the author never received.\n\n"
                   "- Finding 2 differs between the saved block and the reprint.\n"
                   "- Finding 3 of the reprint is not in the saved block.\n\n"
                   "- Hazards:") in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")

        completed = run_program(scratch, helpers, [{**first_round, "tag": "14e"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"stdout": ""}})
        brief_file = helpers / "briefs" / "brief-14e-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a saved block whose reprint prints no finding names each saved finding as missing from the reprint",
              completed.returncode == 0
              and ("answered:\n\n> (it printed no finding)\n\n"
                   "- Finding 1 of the saved block is not in the reprint.\n"
                   "- Finding 2 of the saved block is not in the reprint.\n") in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")

        completed = run_program(scratch, helpers, [{**first_round, "tag": "14p"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {
                                    "stdout": "#follow_up_request pull request 31\n2. fix-later: `a.py:1`: Misnumbered.\n"}})
        check("a reprint that is not a follow-up request block, beside a saved block, exits 1, naming it, and writes "
              "no brief",
              completed.returncode == 1 and "brief not composed: StepFailed" in completed.stderr
              and "is not a follow-up request block" in completed.stderr
              and not (helpers / "briefs" / "brief-14p-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        saved_text_31 = saved_block_31.read_bytes()
        saved_block_31.write_bytes(b"#follow_up_request pull request 31\n1. fix-next: \xff\xfe\n")
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14n"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"stdout": hand_written_31}})
        saved_block_31.write_bytes(saved_text_31)
        check("a saved block that is not UTF-8 exits 1, naming the file, and writes no brief",
              completed.returncode == 1 and "brief not composed: StepFailed" in completed.stderr
              and f"could not read {saved_block_31}" in completed.stderr
              and not (helpers / "briefs" / "brief-14n-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        saved_block_31.unlink()
        saved_block_31.mkdir()
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14c", "claude_reviewer": False}],
                                gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"exit": 1, "stderr": refusal}})
        brief_file = helpers / "briefs" / "brief-14c-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("an entry with no Claude reviewer is composed though its saved block cannot be read, with the "
              "follow-up request facts left out and the follow-up request program not run",
              completed.returncode == 0
              and "- Follow-up request blocks: left out, because this pull request's review tier calls for no "
                  "Claude reviewer.\n" in brief
              and "merge-lane-2's follow-up request for pull request" not in brief
              and not follow_up_calls(scratch),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- brief ---\n{brief}")
        completed = run_program(scratch, helpers, [{**first_round, "tag": "14u"}], gh_routes=follow_up_gh_routes,
                                follow_up_routes={"4": {"stdout": ""}, "31": {"exit": 1, "stderr": refusal}})
        saved_block_31.rmdir()
        check("a saved block that cannot be read exits 1, naming it, and writes no brief",
              completed.returncode == 1 and "brief not composed: StepFailed" in completed.stderr
              and f"could not read {saved_block_31}" in completed.stderr
              and not (helpers / "briefs" / "brief-14u-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        completed = run_program(scratch, helpers, [first_round, {**first_round, "tag": "7b"}],
                                gh_routes=FOLLOW_UP_GH_ROUTES)
        brief_file = helpers / "briefs" / "brief-7-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("the brief lists the merged pull requests whose not-fixed line links to an issue "
              "this pull request closes or to this pull request, in either form",
              completed.returncode == 0
              and ("- Merged pull requests whose not-fixed line links to an issue this pull "
                   "request closes, or to this pull request: #101 \"Kept a workaround\" "
                   "(https://github.com/nedsnodes/nedsnodes/pull/101), whose line is "
                   f"`- #root_cause_not_fixed the harness drops it. #follow_up {ISSUE_THIS_PULL_REQUEST_CLOSES}`; "
                   "#102 \"Kept another\" (https://github.com/nedsnodes/nedsnodes/pull/102), whose "
                   "line is `**Root cause not fixed:** the cause stays until "
                   "https://github.com/NedSchorus/nedschorus/pull/7 merges.`.\n") in brief,
              f"exit {completed.returncode}\n{completed.stderr}\n--- brief ---\n{brief}")
        check("the merged pull requests are read from the timelines of the closing issue and of this pull "
              "request, once each for two briefs",
              [call["argv"][-1] for call in gh_calls(scratch)]
              == ["closingIssuesReferences,body", timeline_path(7), timeline_path(50),
                  "closingIssuesReferences,body"],
              json.dumps(gh_calls(scratch)))

        # Each in the form that gh command prints it.
        for route, what, answer, error_text in (
                ("closing", "closing issues", QUIET_GH_ROUTES["closing"],
                 "HTTP 502: 502 Bad Gateway (https://api.github.com/graphql)"),
                ("timeline", "merged pull requests", QUIET_GH_ROUTES["timeline"]["*"],
                 "gh: Gateway Timeout (HTTP 504)")):
            gateway_error = {"exit": 1, "stderr": error_text + "\n"}
            for responses, outcome in (([gateway_error, answer], "passing"),
                                       ([gateway_error], "failing")):
                routes = {**QUIET_GH_ROUTES,
                          route: {"*": responses} if route == "timeline" else responses}
                (helpers / "briefs" / "brief-10-mac-claude.md").unlink(missing_ok=True)
                completed = run_program(scratch, helpers, [{**first_round, "tag": "10"}], gh_routes=routes)
                asked = sum(1 for call in gh_calls(scratch)
                            if (call["argv"][0] == "api") == (route == "timeline"))
                if outcome == "passing":
                    check(f"gh failing once with `{error_text}` on the {what} is run again, and the brief is written",
                          completed.returncode == 0 and asked == 2
                          and (helpers / "briefs" / "brief-10-mac-claude.md").exists(),
                          f"exit {completed.returncode}, asked {asked}\n{completed.stdout}{completed.stderr}")
                else:
                    check(f"gh failing twice with `{error_text}` on the {what} exits 1 after two tries, naming "
                          "gh's error, and writes no brief",
                          completed.returncode == 1 and asked == 2
                          and "brief not composed: StepFailed" in completed.stderr
                          and error_text in completed.stderr
                          and not (helpers / "briefs" / "brief-10-mac-claude.md").exists(),
                          f"exit {completed.returncode}, asked {asked}\n{completed.stdout}{completed.stderr}")

        routes = {**QUIET_GH_ROUTES, "timeline": {"*": {"exit": 1, "stderr": "gh: Not Found (HTTP 404)\n"}}}
        completed = run_program(scratch, helpers, [{**first_round, "tag": "10"}], gh_routes=routes)
        asked = sum(1 for call in gh_calls(scratch) if call["argv"][0] == "api")
        check("gh failing with an error other than HTTP 502 or 504 is not run again, and exits 1",
              completed.returncode == 1 and asked == 1 and "gh: Not Found (HTTP 404)" in completed.stderr,
              f"exit {completed.returncode}, asked {asked}\n{completed.stdout}{completed.stderr}")

        completed = run_program(scratch, helpers, [{**first_round, "tag": "11"}], token=None)
        check("a missing merge account token exits 1, naming the token file, and asks gh nothing",
              completed.returncode == 1
              and "brief not composed: MergeAccountTokenUnusable" in completed.stderr
              and "ned-review-merge.token" in completed.stderr and not gh_calls(scratch)
              and not (helpers / "briefs" / "brief-11-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        program_spec = importlib.util.spec_from_file_location("brief_compose", PROGRAM)
        program = importlib.util.module_from_spec(program_spec)
        program_spec.loader.exec_module(program)
        found = program.FOLLOW_UP_REQUEST_PULL_REQUEST_NUMBER.findall(
            "#follow_up_request pull request 31\n#follow_up_request# pull request 32\n")
        check("a follow-up request line is read in its open form and in its closed form, with the closing `#`",
              found == ["31", "32"], repr(found))
        log_store = Path("/home/nedlern/nedsnodes-logs")
        default_parent = program.DEFAULT_MERGE_LANE_PULL_REQUEST_REVIEWER_SCRATCH_DIRECTORIES_PARENT_DIRECTORY
        check("the default reviewer scratch parent is outside the log-store, which the "
              "standing text forbids the reviewer to write to",
              default_parent != log_store and log_store not in default_parent.parents,
              str(default_parent))

        fix_round = {**first_round, "tag": "7r2", "head": fix_head,
                     "reviewed_before": first_head, "previous_reviews": "review 1",
                     "new_commits": "One new commit.", "answer": "fixed it",
                     "overlaps": "PR 9"}
        completed = run_program(scratch, helpers, [fix_round])
        brief_file = helpers / "briefs" / "brief-7r2-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        detail = (f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}"
                  f"\n--- brief ---\n{brief}")
        check("a fix-round brief names the nn-head-commit reviewed before and the answer",
              completed.returncode == 0
              and (f"- This nn-head-commit is a fix-round. nn-head-commit reviewed before: "
                   f"`{first_head}` (review 1). One new commit.\n") in brief
              and "- The author's answer to each finding: fixed it\n" in brief, detail)
        check("a fix-round brief counts only the new commit's changes",
              "- Files the new commit touches: `scripts/thing.py` (+1/-1).\n" in brief, detail)
        check("a fix-round brief names the whole pull request's test files and the overlaps",
              "- Test files the whole pull request touches: `scripts/thing-test.py`.\n" in brief
              and "- Other open pull requests changing the same files: PR 9.\n" in brief,
              detail)

        other_instructions = scratch / "other-instructions.md"
        other_instructions.write_text("Other instructions.\n")
        completed = run_program(scratch, helpers, [first_round],
                                "--instructions-file", str(other_instructions))
        brief = (helpers / "briefs" / "brief-7-mac-claude.md").read_text()
        check("--instructions-file replaces the review tools worktree's instructions",
              completed.returncode == 0 and "Other instructions.\n" in brief
              and INSTRUCTIONS not in brief, brief)

        git(repository, "checkout", "-q", "topic")
        git(repository, "mv", "scripts/thing.py", "scripts/thing renamed.py")
        commit_file(repository, "docs/côté notes.md", "notes\n", "rename and a non-ASCII file")
        rename_head = git(repository, "rev-parse", "HEAD")
        git(repository, "checkout", "-q", "main")
        completed = run_program(scratch, helpers, [{**fix_round, "tag": "7r3", "head": rename_head,
                                                    "reviewed_before": fix_head}])
        brief_file = helpers / "briefs" / "brief-7r3-mac-claude.md"
        brief = brief_file.read_text() if brief_file.exists() else ""
        check("a brief names a renamed file by both paths and a non-ASCII path as stored",
              completed.returncode == 0
              and ("- Files the new commit touches: `docs/côté notes.md` (+1/-0), "
                   "`scripts/thing renamed.py` (renamed from `scripts/thing.py`, +0/-0).\n")
              in brief,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}"
              f"\n--- brief ---\n{brief}")

        # New branches only: the cases above and below read main and topic as they stand.
        git(repository, "checkout", "-q", "-b", "main-advanced", main_commit)
        advanced_main = commit_file(repository, "docs/mains-own.md", "main\n", "main's own change")
        git(repository, "checkout", "-q", "-b", "topic-merged-main", rename_head)
        git(repository, "merge", "-q", "--no-ff", "-m", "merge main", "main-advanced")
        merged_main_head = commit_file(repository, "scripts/round-fix.py", "fix\n", "fix after merging main")
        git(repository, "checkout", "-q", "-b", "topic-rewritten", main_commit)
        rewritten_head = commit_file(repository, "scripts/rewritten.py", "rewritten\n", "rewritten head")
        git(repository, "checkout", "-q", "main")
        for name, spec, reason, files in (
                ("a fix-round whose head merged main lists the whole pull request's files from the merge base, "
                 "none of main's",
                 {"tag": "7r4", "head": merged_main_head, "main": advanced_main, "reviewed_before": rename_head},
                 "the commits since the nn-head-commit reviewed before hold merge commit(s) ",
                 "`docs/côté notes.md` (+1/-0), `scripts/round-fix.py` (+1/-0), `scripts/thing renamed.py` (+2/-0)"),
                ("a fix-round whose head does not descend from the nn-head-commit reviewed before lists the whole "
                 "pull request's files from the merge base",
                 {"tag": "7r5", "head": rewritten_head, "reviewed_before": rename_head},
                 "the head does not descend from the nn-head-commit reviewed before",
                 "`scripts/rewritten.py` (+1/-0)")):
            completed = run_program(scratch, helpers, [{**fix_round, **spec}])
            brief_file = helpers / "briefs" / f"brief-{spec['tag']}-mac-claude.md"
            brief = brief_file.read_text() if brief_file.exists() else ""
            fact = next((line for line in brief.splitlines() if line.startswith("- Files the ")), "")
            check(name,
                  completed.returncode == 0
                  and fact.startswith("- Files the whole pull request touches, from the merge base, because "
                                      + reason)
                  and fact.endswith(": " + files + "."),
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}\n--- fact ---\n{fact}")

        for reviewed_before, said in (("", "which names no commit"), ("0" * 40, "which names no commit"),
                                      (None, "is null; set it to a string"), (7, "is 7; set it to a string")):
            completed = run_program(scratch, helpers, [{**fix_round, "tag": "7r6", "reviewed_before": reviewed_before}])
            check(f"a fix-round whose reviewed_before is {json.dumps(reviewed_before)} exits 1 naming the entry's "
                  "field, writing no brief",
                  completed.returncode == 1
                  and ("brief not composed: StepFailed: field `reviewed_before` (the nn-head-commit reviewed in the earlier "
                       "round) of entry `7r6`") in completed.stderr
                  and said in completed.stderr
                  and not (helpers / "briefs" / "brief-7r6-mac-claude.md").exists(),
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        unreadable_head = git(repository, "commit-tree", "-m", "a commit whose object file is emptied",
                              f"{fix_round['head']}^{{tree}}")
        object_file = Path(git(repository, "rev-parse", "--path-format=absolute", "--git-path",
                               f"objects/{unreadable_head[:2]}/{unreadable_head[2:]}"))
        object_file.chmod(0o644)
        object_file.write_bytes(b"")
        for described, reviewed_before, git_error in (
                ("a commit whose object file cannot be read", unreadable_head, "is empty"),
                ("a tree", git(repository, "rev-parse", f"{fix_round['head']}^{{tree}}"), "expected commit type")):
            completed = run_program(scratch, helpers, [{**fix_round, "tag": "7r6", "reviewed_before": reviewed_before}])
            check(f"a fix-round whose reviewed_before is {described} exits 1 with git's error and the entry's field, "
                  "not as a reviewed_before that names no commit, writing no brief",
                  completed.returncode == 1 and git_error in completed.stderr
                  and "of entry `7r6`" in completed.stderr and "names no commit" not in completed.stderr
                  and "If git's error says the value is not a commit, set the field" in completed.stderr
                  and "If it says anything else, leave the field as it is and tell the user" in completed.stderr
                  and "If the error names an entry of the specifications file" not in completed.stderr
                  and not (helpers / "briefs" / "brief-7r6-mac-claude.md").exists(),
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")
        object_file.unlink()

        for trace_variable in ("GIT_TRACE", "GIT_TRACE2_EVENT"):
            completed = run_program(scratch, helpers, [{**fix_round, "tag": "7r6", "reviewed_before": "0" * 40}],
                                    environment_changes={trace_variable: "2"})
            check(f"with {trace_variable} set, a reviewed_before that names no commit is still reported as naming "
                  "no commit, not as a commit git could not check",
                  completed.returncode == 1 and "which names no commit" in completed.stderr
                  and "git could not check it" not in completed.stderr,
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        trace2_global_config = scratch / "trace2-global-config"
        trace2_global_config.write_text("[trace2]\n\teventTarget = 2\n\tnormalTarget = 2\n\tperfTarget = 2\n")
        completed = run_program(scratch, helpers, [{**fix_round, "tag": "7r6", "reviewed_before": "0" * 40}],
                                environment_changes={"GIT_CONFIG_GLOBAL": str(trace2_global_config),
                                                     "GIT_TRACE2_EVENT": "0"})
        check("with trace2 targets in git's global config and GIT_TRACE2_EVENT=0, a reviewed_before that names no "
              "commit is still reported as naming no commit, not as a commit git could not check",
              completed.returncode == 1 and "which names no commit" in completed.stderr
              and "git could not check it" not in completed.stderr,
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        git_stand_in = scratch / "gh-stand-in" / "git"
        git_stand_in.write_text("#!/bin/sh\n"
                                'case "$*" in *"rev-parse --verify --quiet"*) kill -KILL $$ ;; esac\n'
                                f'exec "{shutil.which("git")}" "$@"\n')
        git_stand_in.chmod(0o755)
        completed = run_program(scratch, helpers, [{**fix_round, "tag": "7r7"}])
        git_stand_in.unlink()
        check("git killed while it checks reviewed_before exits 1 with git's own exit status, not as a "
              "reviewed_before that names no commit, writing no brief",
              completed.returncode == 1 and "exit -9" in completed.stderr
              and "names no commit" not in completed.stderr
              and not (helpers / "briefs" / "brief-7r7-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        completed = run_program(scratch, helpers, [{**first_round, "tag": "8", "number": 8}])
        check("a pull request with no merged worktree exits 1, writing no brief",
              completed.returncode == 1 and "brief not composed" in completed.stderr
              and not (helpers / "briefs" / "brief-8-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")

        for body, what in (("\n", "a blank description"), (None, "no description")):
            (helpers / "briefs" / "brief-10-mac-claude.md").unlink(missing_ok=True)
            completed = run_program(scratch, helpers, [{**first_round, "tag": "10"}],
                                    gh_routes={**QUIET_GH_ROUTES, "closing": closing_route(body=body)})
            brief_file = helpers / "briefs" / "brief-10-mac-claude.md"
            brief = brief_file.read_text() if brief_file.exists() else ""
            check(f"{what} is said to be empty",
                  completed.returncode == 0
                  and brief.endswith("`#no_defect_fixed` line.\n\n(the description is empty)\n"),
                  f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}"
                  f"\n--- brief ---\n{brief}")

        completed = run_program(scratch, helpers, [{**first_round, "tag": "11"}],
                                gh_routes={**QUIET_GH_ROUTES, "closing": {
                                    "exit": 1, "stderr": "HTTP 502: bad gateway\n"}})
        check("gh failing to read the pull request exits 1, names gh's reason and says to "
              "run again once, writing no brief",
              completed.returncode == 1
              and "HTTP 502: bad gateway" in completed.stderr
              and "run this again once" in completed.stderr
              and not (helpers / "briefs" / "brief-11-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")


        (scratch / "standing.md").write_text("A standing text with no instructions line.\n")
        completed = run_program(scratch, helpers, [{**first_round, "tag": "9"}])
        check("a composer refusal exits 1 and names the composer's reason",
              completed.returncode == 1 and "marker lines" in completed.stderr
              and not (helpers / "briefs" / "brief-9-mac-claude.md").exists(),
              f"exit {completed.returncode}\n{completed.stdout}{completed.stderr}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    class MergedWithOldName:
        def linking_to(self, item):
            return [{"number": 5, "title": "Kept with an old link", "url": "https://github.com/nedsnodes/nedsnodes/pull/5",
                     "body": f"#root_cause_not_fixed it stays. #follow_up https://github.com/{program.repository_names.OLD_REPOSITORY}/pull/7"}]
    old_name_fact = program.follow_up_pull_requests_text(7, [], MergedWithOldName())
    check("a not-fixed line linking this pull request by the repository's old name, which GitHub redirects, is found",
          "#5 " in old_name_fact, old_name_fact)
    class MergedLinkingClosedIssueByOldName:
        def linking_to(self, item):
            return [{"number": 5, "title": "Left an issue open", "url": "https://github.com/nedsnodes/nedsnodes/pull/5",
                     "body": f"#root_cause_not_fixed it stays. #follow_up https://github.com/{program.repository_names.OLD_REPOSITORY}/issues/9"}]
    old_issue_fact = program.follow_up_pull_requests_text(
        30, [{"url": "https://github.com/nedsnodes/nedsnodes/issues/9"}], MergedLinkingClosedIssueByOldName())
    check("a not-fixed line linking a closing issue by the repository's name before the project rename is found",
          "#5 " in old_issue_fact, old_issue_fact)
    if failures:
        print(f"\n{len(failures)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
