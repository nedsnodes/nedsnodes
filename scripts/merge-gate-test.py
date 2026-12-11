#!/usr/bin/env python3
"""Tests for merge-gate.sh.

Runs the gate under bash with a stand-in `gh` first on PATH. The stand-in serves
responses captured from real read-only GitHub calls, stored in
merge-gate-test-captured-github-responses/ with capture-record.json beside them:
the command, machine, gh version, UTC time, exit code and stderr of each
capture. No fixture here was typed. Where a case needs a value the captures do
not hold together — a merged pull request reads mergeStateStatus UNKNOWN, so a
passing case must be given CLEAN — the suite changes that one field and takes
the value's spelling from another capture that holds it (CLEAN from cli/cli
14475, DIRTY from nedschorus 600, isDraft true from cli/cli 14507, and an
edited comment's updated_at from the next comment in pytorch 114309's inline
capture). Where a case needs a review or inline channel as it stood earlier, it
serves a leading slice of the captured channel: GitHub returns both oldest
first, so a prefix is the channel as it read before the next item was posted.

The pagination cases are the regression tests for the worst finding, F1: the
gate read one page of 30 items per channel. Their channels are pytorch/pytorch
pull requests 114309 (54 inline, 53 issue, 51 reviews) and 190902 (42 reviews,
the head's approval at index 41, an older one at 23). Nothing in this repository
reached 30 items in any channel when measured 2026-09-22. For each, the
stand-in serves the full paginated capture when the gate passes --paginate and
the captured first page when it does not, which is what gh does.

The stand-in logs every call with the GH_TOKEN it saw. Every case that reaches
gh asserts it was called, that each call named the case's pull request, and
that the token was the one in the case's token file, so a case cannot pass by
reaching the real gh or the real credential. Cases that must stop before gh
assert the log is empty. A run in which the stand-in fails for a reason of its own,
such as a call it was given no route for, fails the suite whatever its case expects.

Exit codes are asserted exactly: 0 passed, 1 refused, 2 could not run.

THE LIVE-CHAIN CASES ARE THE REGRESSION TESTS FOR F4'S WITHDRAWAL. F4 refused
an approval by ned-review-merge, which refused both shapes merge-lane-2's merges
produced on 2026-09-23: pull request 665, approved only by ned-review-merge, and
667, approved by mac-claude and then by ned-review-merge. The user ruled F4 out
2026-09-23. Both live-chain cases pass on those captures, and the mutation that
re-adds the filter turns 665 red. 667 is not its target: with the filter back,
667 pins mac-claude's approval, and the merge account's own later approval moves
reviewed-since past it, so it passes.

THE THIRD LIVE-CHAIN CASE IS A PULL REQUEST THE MERGE ACCOUNT OPENED. GitHub
refuses an approval from the author, so on PR 687 mac-claude approved (the pin)
and ned-review-merge then posted its review as COMMENTED. reviewed-since is the
later of the pin and the merge account's own latest review, so that review is
not new activity; the mutation back to the pin alone turns the case red.

reviewed-since is never earlier than the pin, so the pin is not counted as new
activity: case LANE 662, whose pin is the merge account's own approval, and case
A1 go red when the review count's boundary moves to at-or-after.

CASE LANE 5284 is the pull request whose merge the gate refused while callers
passed reviewed-since themselves: its only review is mac-claude's approval, whose
one inline comment is stamped at the approval's own second, and the merge
account never reviewed it, so a reviewed-since before the approval counted that
comment as new. The gate passes it on the captures, and goes red when
reviewed-since is worked out without the pin.

AN INLINE COMMENT POSTED WITH A REVIEW THE CALLER WROTE OR READ IS READ AT THAT
REVIEW'S TIME. GHI "The merge gate refuses a merge when the merge account's own
review carries inline comments stamped a second later",
https://github.com/nedsnodes/nedsnodes/issues/729. On PR 722, "A handoff's
worktree cleaner stopped at its time bound is counted and leaves no process
running", ned-review-merge's COMMENTED review read 20:43:02Z and its three
inline comments 20:43:03Z, one second after reviewed-since. Case LANE 722
replays the review channel as it stood then, before the body-only review
merge-lane-2 posted to get past the gate, and the mutation that reads every
comment at its own timestamp again turns it red. pytorch 114309's pin, malfet's approval, is the
same shape from another account, and shows why the gate does not test
updated_at == created_at: its two comments were drafted minutes before the
approval and updated a second after it, and nobody edited them. The F6 case
beside it changes only one of those comments' updated_at, to make it an edit
after reviewed-since, and it must still count. A comment keeps its own time when
its review is any other account's: the pytorch case that moves the pin to
drisspg's review's second holds that.

Every case runs once, before the mutations, against an unmutated COPY of the
gate in a scratch directory, made as each mutated copy is made, so a case that
goes red on a mutated copy went red because of the mutation and not because the
copy lacks a file the gate needs. The mutation section then reruns named cases
against a mutated copy, one mutation per fix, and requires each to go red. The
file under test is never modified, so no revert can discard uncommitted work.
Each mutation asserts that its replacement text was found. After the mutations,
case A1, everything in order, runs against the real scripts/merge-gate.sh, so
the gate is shown to pass where it is installed, not only as a copy. Each copy
has a copy of the description reader,
pull-request-description-defect-line-root-cause-status-and-follow-up-link-reader.py,
beside it, because the gate runs the reader from its own directory; the reader's
patterns are mutation-checked by the reader's own test.

F7, UNSTABLE on the merge-state allow-list, has no case by the user's ruling.

THE RERUN CASES. The gate runs a read that fails with HTTP 502 or 504 once more.
A route's "first_call_fails_after_printing" makes the stand-in fail the read's first try.

THE DESCRIPTION CASES. The gate refuses a pull request whose description has no
line beginning "#root_cause", "#root_cause_not_fixed" or "#no_defect_fixed", or
one of the colon-and-period labels "Root cause:", "Root cause not fixed:" or
"No defect fixed.", which descriptions written before the hashtags carry. The
stand-in serves the description read, `gh pr view --json body`, from the route
"body"; a case that arranges none is served the 1364 capture, a description
with a plain "Root cause:" line, so every other case reaches its own point. Each
description is captured from a nedschorus pull request, merged unless said: 1364
plain, 1360 "Root cause not fixed:", 1278 an indented bullet, 1320 (open when
captured) bold type, 1363 no label at all, 1279 "Root cause:" only in the
middle of lines, and 1298 and 1360 a "Root cause not fixed:" line with no
"#follow_up" link, which the gate refuses. No capture carries "No defect
fixed." or a hashtag, and none carries a label without its colon or period, so
those cases append a line to the 1363 capture.

THE FOLLOW-UP CASES. A not-fixed line, in either form, must carry "#follow_up"
and then a link to a GitHub issue or pull request, and the gate refuses when
GitHub shows that issue closed as not planned or that pull request closed
without merging. The stand-in serves each link's lookup, `gh api
repos/<owner>/<repo>/issues/<n>`, from the route "link <endpoint>", one capture
per state: 1154 an open issue, 1585 an issue closed as completed, 735 one
closed as not planned, 1636 an open pull request, 1724 a merged one, 1639 one
closed without merging, and 999999 a number GitHub does not find. A link with a
#fragment or a sub-path is read as the issue or pull request it names. The gate
refuses a link to the pull request being merged before any lookup, and a
/pull/<n> link whose lookup shows an issue. On a pass the gate prints, after
the merge command, each link to an open issue in this repository, for
merge-lane-2 to send the author; the 1154 capture served at another
repository's endpoint stands for an open issue there, which is not printed.

Run: python3 scripts/merge-gate-test.py
"""

import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GATE = Path(__file__).with_name("merge-gate.sh")
DESCRIPTION_DEFECT_LINE_READER = Path(__file__).with_name(
    "pull-request-description-defect-line-root-cause-status-and-follow-up-link-reader.py")
NO_SANDBOX_SUITES_PROGRAM = Path(__file__).with_name("no-sandbox-test-suites-run-on-main-in-a-quiet-gap.py")
FAILED_SUITES_RECORD_PROGRAM = Path(__file__).with_name("merge-lane-failed-after-merge-test-suites-on-main-record.py")
VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH = Path(__file__).resolve().with_name("merge-gate-approval-or-changes-request-review-has-review-posting-program-marks-check.py")
GIT_REDIRECTING_ENVIRONMENT_COMMON = Path("nn-systems/general-tools/git_redirecting_environment_variables_removal__common.py")
GIT_MACHINE_READABLE_OUTPUT_COMMON = Path("nn-systems/general-tools/git_machine_readable_output_runner_and_parser__common.py")
GH_READ_COMMAND_PROGRAM = Path("nn-systems/general-tools/gh-read-command-run-once-more-on-http-502-or-504.py")
REPOSITORY_NAMES_COMMON = Path("nn-systems/general-tools/github_repository_name_and_name_before_project_rename__common.py")
FIXTURES = Path(__file__).with_name("merge-gate-test-captured-github-responses")
BASH = shutil.which("bash")
TEST_TOKEN = "merge-gate-test-token-not-a-credential"
CHAIN_GATE_LINE = ('bash walk-ledgers/merge-gate.sh "$PR" "$HEAD" '
                   '|| { echo "GATE REFUSED; not merging"; exit 1; }')

LINK_LOOKUP = re.compile(r"repos/[^/]+/[^/]+/issues/[0-9]+")

failures = []
scratch = Path(tempfile.mkdtemp(prefix="merge-gate-test-"))

# Launched about 1300 times a test run, so it is bash, which starts in about a tenth of
# Python's time. It calls nothing through PATH, because some cases cut PATH down to the
# stand-in's own directory. The route keys are written into its case statement, and each
# call is logged as NUL-separated fields: the field count, then the token, then argv.
# Each exit it makes for a reason of its own also goes in a failure log that run_gate reads,
# because the gate turns every gh failure into the same exit 2 and message, and a route
# may script any exit code.
# An exported BASH_ENV is not handled: bash sources it before the stand-in reads GH_TOKEN.
GH_STAND_IN_TEMPLATE = f"#!{BASH}\n" + r"""stand_in_failed() {
  printf 'merge-gate-test stand-in: %s\n' "$2" >&2
  printf '%s\n' "$2" >>"$MERGE_GATE_TEST_GH_STAND_IN_FAILURE_LOG"
  exit "$1"
}
log=$MERGE_GATE_TEST_GH_CALL_LOG
if [ "${GH_TOKEN+set}" = set ]; then token="1$GH_TOKEN"; else token=0; fi
printf '%s\0' "$(($# + 1))" "$token" "$@" >>"$log" ||
  stand_in_failed 96 "could not log the call to $log"
arguments=("$@")
key=unknown
if [ "$1" = pr ] && [ "$2" = view ]; then
  key=missing-json
  for ((index = 2; index < $#; index++)); do
    if [ "${arguments[index]}" = --json ]; then
      if [ "${arguments[index + 1]}" = body ]; then key=body; else key=state; fi
      break
    fi
  done
elif [ "$1" = api ] && [[ $2 =~ ^repos/[^/]+/[^/]+/issues/[0-9]+$ ]]; then
  key="link $2"
elif [ "$1" = api ]; then
  if [[ $2 =~ /reviews/[0-9]+/comments$ ]]; then key=review-comments
  elif [[ $2 == */reviews ]]; then key=reviews
  elif [[ $2 == */issues/* ]]; then key=issue
  elif [[ $2 == */comments ]]; then key=inline
  fi
  page=first-page
  for argument in "$@"; do [ "$argument" = --paginate ] && page=paginated; done
  key="$key:$page"
fi
case "$key" in
@ROUTES@
esac
printf -v call ' %q' "$@"
stand_in_failed 97 "unarranged gh call:$call"
"""


def gh_stand_in(routes, case_dir):
    """The gh stand-in for one case: each route's stdout in a file of the case's own, sent
    with the real cat, its short stderr written by bash itself, then its exit status. A
    route's "first_call_fails_after_printing", (stdout, stderr), replaces its first answer, with exit 1.
    A route's "after_route_served", {"route": key, "stdout": text}, is its answer once the route
    named has been served, for a case where something is posted between two of the gate's reads."""
    cat = shlex.quote(shutil.which("cat"))
    numbers = {key: number for number, key in enumerate(routes)}
    arms = []
    for number, (key, route) in enumerate(routes.items()):
        stdout_file = case_dir / f"route-{number}-stdout"
        stdout_file.write_bytes(route["stdout"].encode("utf-8", "surrogateescape"))
        stderr = route.get("stderr", "")
        sent = shlex.quote(str(stdout_file))
        first_call = ""
        if "first_call_fails_after_printing" in route:
            first_stdout, first_stderr = route["first_call_fails_after_printing"]
            called = shlex.quote(str(case_dir / f"route-{number}-called"))
            first_call = (f"if [ ! -e {called} ]; then : >{called}"
                          f" || stand_in_failed 95 {shlex.quote(f'could not record the first call of {key}')};"
                          f" printf %s {shlex.quote(first_stdout)}; printf %s {shlex.quote(first_stderr)} >&2; exit 1; fi; ")
        served = shlex.quote(str(case_dir / f"route-{number}-served"))
        mark_served = (f": >{served}"
                       f" || stand_in_failed 94 {shlex.quote(f'could not record that {key} was served')}; ")
        if "after_route_served" in route:
            later = route["after_route_served"]
            later_file = case_dir / f"route-{number}-stdout-after-route-served"
            later_file.write_bytes(later["stdout"].encode("utf-8", "surrogateescape"))
            other_served = shlex.quote(str(case_dir / f"route-{numbers[later['route']]}-served"))
            first_call += (f"if [ -e {other_served} ]; then {mark_served}{cat} {shlex.quote(str(later_file))}"
                           f" || stand_in_failed 98 {shlex.quote(f'could not send {later_file}')}; exit 0; fi; ")
        arms.append(f"  {shlex.quote(key)}) {mark_served}{first_call}{cat} {sent}"
                    + f" || stand_in_failed 98 {shlex.quote(f'could not send {stdout_file}')};"
                    + (f" printf %s {shlex.quote(stderr)} >&2;" if stderr else "")
                    + f" exit {int(route.get('exit', 0))} ;;")
    return GH_STAND_IN_TEMPLATE.replace("@ROUTES@", "\n".join(arms))


def gh_calls(call_log):
    """The stand-in's log as {"argv", "gh_token"} records, gh_token None when GH_TOKEN was unset."""
    fields = call_log.read_bytes().decode("utf-8", "surrogateescape").split("\0")
    calls, position = [], 0
    while position < len(fields) - 1:
        count = int(fields[position])
        token, *argv = fields[position + 1:position + 1 + count]
        calls.append({"argv": argv, "gh_token": token[1:] if token.startswith("1") else None})
        position += 1 + count
    return calls


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def captured(name):
    path = FIXTURES / name
    if not path.exists():
        raise SystemExit(f"merge-gate-test: captured fixture missing: {path}")
    return path


def channel_items(path):
    """Every item of a channel capture: gh --paginate prints one array per page."""
    decoder = json.JSONDecoder()
    text = Path(path).read_text()
    position, items = 0, []
    while True:
        while position < len(text) and text[position].isspace():
            position += 1
        if position >= len(text):
            return items
        page, position = decoder.raw_decode(text, position)
        items.extend(page)


def scratch_file(suffix, text):
    """A new file in the scratch directory holding text, with mkstemp's descriptor closed."""
    descriptor, name = tempfile.mkstemp(dir=scratch, suffix=suffix)
    with os.fdopen(descriptor, "w") as file:
        file.write(text)
    return Path(name)


def captured_value(state_capture, field):
    return json.loads(captured(state_capture).read_text())[field]


def arranged_state(state_capture, **fields):
    state = json.loads(captured(state_capture).read_text())
    state.update(fields)
    return scratch_file("-state.json", json.dumps(state, separators=(",", ":")) + "\n")


def channel_prefix(channel_capture, through_id, changed_fields=None):
    """The captured channel as it stood when the item with through_id was the newest.
    changed_fields, {item id: {field: value}}, changes only those fields of those items."""
    items = channel_items(captured(channel_capture))
    ids = [item["id"] for item in items]
    kept = items[:ids.index(through_id) + 1]
    for item_id, fields in (changed_fields or {}).items():
        kept[ids.index(item_id)].update(fields)
    return scratch_file("-channel.json", json.dumps(kept))


def channel_routes(channel, paginated, first_page=None):
    """Routes for one channel. first_page defaults to the paginated capture,
    which capture-record.json shows byte-identical for channels under a page."""
    return {f"{channel}:paginated": {"stdout_file": str(paginated)},
            f"{channel}:first-page": {"stdout_file": str(first_page or paginated)}}


def captured_channel_routes(channel, stem):
    first_page = FIXTURES / f"{stem}-first-page-only.json"
    return channel_routes(channel, captured(f"{stem}-paginated.json"),
                          first_page if first_page.exists() else None)


DESCRIPTION_WITH_ROOT_CAUSE = "nedschorus-nedschorus-1364-pr-view-body.json"
QUIET_INLINE = captured_channel_routes("inline", "nedschorus-nedschorus-665-inline-channel")
QUIET_ISSUE = captured_channel_routes("issue", "nedschorus-nedschorus-665-issue-channel")
CLEAN = captured_value("cli-cli-14475-pr-view-state.json", "mergeStateStatus")


def review(channel_capture, review_id):
    for item in channel_items(captured(channel_capture)):
        if item["id"] == review_id:
            return item
    raise SystemExit(f"merge-gate-test: review {review_id} not in {channel_capture}")


# merge-lane-2's reviews posted through scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py,
# whose marks the gate requires of ned-review-merge's latest review with a verdict: an approval and a
# request for changes with four blocking comments, from the captures named below.
POSTED_REVIEWS = "nedsnodes-nedsnodes-3885-reviews-channel-paginated.json"
POSTED_APPROVAL_BODY = review(POSTED_REVIEWS, 5988089520)["body"]
POSTED_REQUEST_BODY = review(POSTED_REVIEWS, 5952986576)["body"]
POSTED_REQUEST_COMMENTS = "nedsnodes-nedsnodes-3885-review-5952986576-comments-paginated.json"
HAND_TYPED_REQUEST_COMMENTS = "nedsnodes-nedsnodes-3881-review-5949985134-comments-paginated.json"


def as_posted(channel_capture, through_id=None):
    """{review id: {"body": ...}} giving each of ned-review-merge's approvals and requests for changes in the
    channel, up to the one with through_id, the body the posting program writes, for a case about something
    else that replays a review merge-lane-2 posted before the gate required the posting program's marks."""
    bodies = {"APPROVED": POSTED_APPROVAL_BODY, "CHANGES_REQUESTED": POSTED_REQUEST_BODY}
    items = channel_items(captured(channel_capture))
    ids = [item["id"] for item in items]
    kept = items[:ids.index(through_id) + 1] if through_id is not None else items
    return {item["id"]: {"body": bodies[item["state"]]} for item in kept
            if item["user"]["login"] == "ned-review-merge" and item["state"] in bodies}


def whole_channel_as_posted(channel_capture):
    last_id = channel_items(captured(channel_capture))[-1]["id"]
    return channel_routes("reviews", channel_prefix(channel_capture, last_id, as_posted(channel_capture)))


def review_comments_routes(capture):
    return channel_routes("review-comments", captured(capture))


# The base every refusal case varies: nedschorus PR 667's review channel as it
# stood after its first review, mac-claude's approval of the merged head, with
# both comment channels quiet and the state given CLEAN.
BASE_PR = "667"
BASE_REVIEWS = "nedschorus-nedschorus-667-reviews-channel-paginated.json"
BASE_APPROVAL = review(BASE_REVIEWS, 5286260878)
BASE_HEAD = captured_value("nedschorus-nedschorus-667-pr-view-state.json", "headRefOid")


def base_routes(pin_fields=None, **state_fields):
    """pin_fields, {field: value}, changes only those fields of the pin."""
    fields = {"mergeStateStatus": CLEAN}
    fields.update(state_fields)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-667-pr-view-state.json", **fields))}}
    routes.update(channel_routes("reviews", channel_prefix(
        BASE_REVIEWS, BASE_APPROVAL["id"], pin_fields and {BASE_APPROVAL["id"]: pin_fields})))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    return routes


class Run:
    def __init__(self, completed, calls, home=None):
        self.home = home
        self.code = completed.returncode
        self.stdout = completed.stdout
        self.stderr = completed.stderr
        self.calls = calls

    def summary(self):
        return (f"exit {self.code}, {len(self.calls)} gh call(s), "
                f"stdout {self.stdout.strip()[:300]!r}, stderr {self.stderr.strip()[:300]!r}")


# A stand-in jq that fails when one of its arguments is the case's filter, and
# runs the real jq for every other call.
JQ_STAND_IN = """#!/usr/bin/env bash
for argument in "$@"; do
  if [ "$argument" = "$MERGE_GATE_TEST_JQ_FAILING_FILTER" ]; then
    echo "jq: error: injected failure" >&2
    exit 5
  fi
done
exec "$MERGE_GATE_TEST_REAL_JQ" "$@"
"""

# A stand-in python3 that fails when it is asked to run the program the case names,
# and runs the real python3 for every other call, such as the gh stand-in's.
PYTHON3_STAND_IN = """#!/usr/bin/env bash
case "$1" in
  */"$MERGE_GATE_TEST_PYTHON3_FAILING_PROGRAM")
    echo "python3: injected failure" >&2
    exit 5 ;;
esac
exec "$MERGE_GATE_TEST_REAL_PYTHON3" "$@"
"""


def gate_copy(text):
    """A copy of the gate holding `text`, in a directory of its own beside a copy
    of the description reader, which the gate runs from its own directory."""
    # Laid out as in the repository, since the no-sandbox suites' program loads a module by
    # its path from the repository's top.
    top = Path(tempfile.mkdtemp(dir=scratch))
    directory = top / "scripts"
    directory.mkdir()
    shutil.copyfile(DESCRIPTION_DEFECT_LINE_READER, directory / DESCRIPTION_DEFECT_LINE_READER.name)
    shutil.copyfile(NO_SANDBOX_SUITES_PROGRAM, directory / NO_SANDBOX_SUITES_PROGRAM.name)
    shutil.copyfile(FAILED_SUITES_RECORD_PROGRAM, directory / FAILED_SUITES_RECORD_PROGRAM.name)
    (top / GIT_REDIRECTING_ENVIRONMENT_COMMON).parent.mkdir(parents=True)
    for program in (GIT_REDIRECTING_ENVIRONMENT_COMMON, GIT_MACHINE_READABLE_OUTPUT_COMMON, REPOSITORY_NAMES_COMMON,
                    GH_READ_COMMAND_PROGRAM):
        shutil.copyfile(Path(__file__).resolve().parent.parent / program, top / program)
    # A link, not a copy: the check loads the posting program and its modules from its own resolved directory.
    (directory / VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH.name).symlink_to(VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH)
    # The input recorder sees only the link's scratch path when the gate runs the check, so
    # read the check by its checkout path here, or a change to it alone selects no run of this suite.
    VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH.read_bytes()
    copy = directory / "merge-gate.sh"
    copy.write_text(text)
    return copy


def run_gate(gate, pr, expected, routes, token=TEST_TOKEN, path_override=None,
             wrapper=None, arguments=None, jq_failing_filter=None, description_reader_fails=False,
             marks_check_fails=False,
             cwd=None, no_sandbox_suites_state=None, failed_suites_record=None):
    case_dir = Path(tempfile.mkdtemp(dir=scratch))
    home = case_dir / "home"
    if failed_suites_record is not None:
        record_file = home / ".local" / "state" / "nedsnodes" / "failed-after-merge-test-suites-on-main.json"
        record_file.parent.mkdir(parents=True)
        record_file.write_text(failed_suites_record if isinstance(failed_suites_record, str)
                               else json.dumps(failed_suites_record))
    if no_sandbox_suites_state is not None:
        state_file = (home / ".local" / "state" / "nedsnodes"
                      / "no-sandbox-test-suites-run-on-main-in-a-quiet-gap.json")
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(no_sandbox_suites_state if isinstance(no_sandbox_suites_state, str)
                              else json.dumps(no_sandbox_suites_state))
    token_dir = home / ".config" / "nedsnodes"
    token_dir.mkdir(parents=True)
    if token is not None:
        (token_dir / "ned-review-merge.token").write_text(token)
    stand_in_dir = case_dir / "bin"
    stand_in_dir.mkdir()
    if jq_failing_filter is not None:
        (stand_in_dir / "jq").write_text(JQ_STAND_IN)
        (stand_in_dir / "jq").chmod(0o755)
    python3_failing_program = (DESCRIPTION_DEFECT_LINE_READER.name if description_reader_fails
                               else VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH.name if marks_check_fails else None)
    if python3_failing_program:
        (stand_in_dir / "python3").write_text(PYTHON3_STAND_IN)
        (stand_in_dir / "python3").chmod(0o755)
    routes = dict(routes)
    routes.setdefault("body", {"stdout_file": str(captured(DESCRIPTION_WITH_ROOT_CAUSE))})
    def read_stdout_file(route):
        return Path(route["stdout_file"]).read_text(encoding="utf-8", errors="surrogateescape")
    routes = {key: {**route, "stdout": read_stdout_file(route),
                    **({"after_route_served": {"route": route["after_route_served"]["route"],
                                               "stdout": read_stdout_file(route["after_route_served"])}}
                       if "after_route_served" in route else {})}
              for key, route in routes.items()}
    # The routes served, defaults included, for G4 to read beside the case's home.
    (case_dir / "routes.json").write_text(json.dumps(routes))
    stand_in = stand_in_dir / "gh"
    stand_in.write_text(gh_stand_in(routes, case_dir))
    stand_in.chmod(0o755)
    call_log = case_dir / "gh-calls.jsonl"
    call_log.write_text("")
    failure_log = case_dir / "gh-stand-in-failures"
    failure_log.write_text("")
    environment = {key: value for key, value in os.environ.items() if key != "GH_TOKEN"}
    environment.update(
        HOME=str(home),
        PATH=path_override(stand_in_dir) if path_override else
        f"{stand_in_dir}{os.pathsep}{os.environ['PATH']}",
        MERGE_GATE_TEST_GH_CALL_LOG=str(call_log),
        MERGE_GATE_TEST_GH_STAND_IN_FAILURE_LOG=str(failure_log))
    if jq_failing_filter is not None:
        environment.update(MERGE_GATE_TEST_JQ_FAILING_FILTER=jq_failing_filter,
                           MERGE_GATE_TEST_REAL_JQ=shutil.which("jq"))
    if python3_failing_program:
        environment.update(MERGE_GATE_TEST_REAL_PYTHON3=shutil.which("python3"),
                           MERGE_GATE_TEST_PYTHON3_FAILING_PROGRAM=python3_failing_program)
    if arguments is None:
        arguments = [str(pr), expected]
    if wrapper:
        # The live chain's own line, with its relative path pointed at this gate.
        environment["GATE"] = str(gate)
        command = [BASH, "-c", 'PR=$1 HEAD=$2; ' +
                   wrapper.replace("walk-ledgers/merge-gate.sh", '"$GATE"'),
                   "chain", *arguments]
    else:
        command = [BASH, str(gate), *arguments]
    completed = subprocess.run(command, capture_output=True, text=True, env=environment,
                               timeout=120, cwd=cwd)
    calls = gh_calls(call_log)
    # A failed check of its own, not only the case's verdict: a mutation counts a false
    # verdict as caught.
    stand_in_failures = failure_log.read_text()
    if stand_in_failures:
        check(f"the gh stand-in served every call of merge-gate.sh {shlex.join(arguments)}",
              False, stand_in_failures.strip())
    return Run(completed, calls, home)


def is_link_lookup(call):
    return call["argv"][:1] == ["api"] and LINK_LOOKUP.fullmatch(call["argv"][1]) is not None


def reached_gh_honestly(run, pr):
    """The stand-in was called, only for this pull request apart from the lookups of
    the links a description names, and always with the case's token."""
    return (bool(run.calls)
            and all(pr in " ".join(call["argv"]) for call in run.calls if not is_link_lookup(call))
            and all(call["gh_token"] == TEST_TOKEN for call in run.calls))


def stopped_before_gh(run):
    return not run.calls


def refused_with(run, pr, *phrases):
    return (run.code == 1 and reached_gh_honestly(run, pr)
            and all(phrase in run.stderr for phrase in phrases))


def could_not_run_before_gh(run, *phrases):
    return run.code == 2 and stopped_before_gh(run) and all(p in run.stderr for p in phrases)


def could_not_run_after_gh(run, pr, *phrases):
    return (run.code == 2 and reached_gh_honestly(run, pr)
            and all(phrase in run.stderr for phrase in phrases))


# Lines the gate adds after a first line, shared by several messages.
RERUN_ONCE_GH = "Run the gate again once; if it fails the same way, tell the user this message and gh's error."
JQ_ERROR_ABOVE = "\nAny error jq printed is just above this line.\n"
RERUN_ONCE_JQ = "Run the gate again once; if it fails the same way, tell the user this message and jq's error."
TOKEN_LINES = (
    "\nThe gate reads GitHub only as the merge account, ned-review-merge, and stops rather than "
    "read as gh's stored account.\n",
    "\nTell the user this message: only the user can restore the token.\n")
NEW_ACTIVITY_LINES = (
    "the inline comments, the issue comments and the reviews.\n",
    "\nIf any raises a finding, do not merge until the finding is fixed, or answered with a reason "
    "that shows it does not hold; a fix moves the nn-head-commit, which then needs its own approving review.\n",
    "\nWhen nothing is left open, post a review as the merge account saying what you read, with a review "
    "file holding only {\"body\": <what you read>} and the command python3 "
    "scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py --pull-request ",
    " --github-account ned-review-merge <review file>. Check that "
    "nothing was posted or edited between your reading and that review; if something was, read it and repeat "
    "from the first line. Then run the gate again: that review is now ned-review-merge's latest, so it "
    "becomes reviewed-since.\n")


def full_hash_line(pr):
    return (f"\nPass the nn-head-commit's full hash in lower case, as gh pr view {pr} --json headRefOid "
            "--jq .headRefOid prints it, then run the gate again.\n")


def passed_pinned_to(run, pr, sha):
    return (run.code == 0 and reached_gh_honestly(run, pr)
            and f"--match-head-commit {sha}" in run.stdout)


# ---------------------------------------------------------------------------
# Cases. Each returns (ok, detail) for the gate at the path it is given, so the
# mutation section can rerun it against a mutated copy.
# ---------------------------------------------------------------------------

def case_gate_run_from_another_directory_finds_its_reader(gate):
    elsewhere = Path(tempfile.mkdtemp(dir=scratch))
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(), cwd=elsewhere)
    return run.code == 0 and "gate passed" in run.stdout, run.summary()


fixtures_opened_here = None


def fixture_open_noted(event, arguments):
    if event == "open" and fixtures_opened_here is not None and isinstance(arguments[0], str):
        fixtures_opened_here.add(arguments[0])


sys.addaudithook(fixture_open_noted)


def case_every_served_fixture_is_opened_by_the_suite_itself(gate):
    """The runner's input recorder sees only this process: the -IS stand-in loads no recorder."""
    global fixtures_opened_here
    routes = base_routes()
    fixtures_opened_here = set()
    try:
        run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    finally:
        opened, fixtures_opened_here = fixtures_opened_here, None
    # The routes run_gate served, its own defaults included, not the routes this case passed in.
    served = json.loads((run.home.parent / "routes.json").read_text())
    unopened = sorted({route["stdout_file"] for route in served.values()
                       if route["stdout_file"] not in opened})
    return run.code == 0 and not unopened, f"not opened by the suite: {unopened}; {run.summary()}"


NEW_ACTIVITY_COUNT_OPTION = "--print-new-activity-count-after-reviewed-since-bound"


def new_activity_count_run(gate, routes, pr=BASE_PR):
    return run_gate(gate, pr, None, routes, arguments=[NEW_ACTIVITY_COUNT_OPTION, pr])


def case_new_activity_count_quiet(gate):
    """The count mode reads no pull request state and finds nothing after the pin on quiet channels."""
    routes = base_routes()
    del routes["state"]
    run = new_activity_count_run(gate, routes)
    return run.code == 0 and run.stdout == "0\n" and not run.stderr, run.summary()


def issue_comments_at(*times):
    return channel_routes("issue", scratch_file("-channel.json", json.dumps(
        [{"id": index, "created_at": time, "updated_at": time} for index, time in enumerate(times, 1)])))


def case_new_activity_count_matches_the_gates_refusal(gate):
    """With issue comments after the pin, the count mode prints the number the gate's own refusal names
    for reviewed-since at the pin."""
    routes = base_routes()
    # One comment before the pin, two after it.
    routes.update(issue_comments_at("2026-09-23T02:00:00Z", "2026-09-23T03:00:00Z", "2026-09-24T09:00:00Z"))
    refusal = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    counted = [line.split(" issue comment(s)")[0].rsplit(" ", 1)[-1] for line in refusal.stderr.splitlines()
               if " issue comment(s) posted or edited since " in line]
    run = new_activity_count_run(gate, routes)
    return (refusal.code == 1 and counted == ["2"]
            and run.code == 0 and run.stdout == f"{counted[0]}\n", f"{refusal.summary()}; {run.summary()}")


def case_new_activity_count_without_a_pin_counts_everything(gate):
    """With no approval and no review by the merge account, every comment on the pull request is new."""
    routes = base_routes()
    routes.update(channel_routes("reviews", scratch_file("-channel.json", "[]")))
    routes.update(issue_comments_at("2020-01-01T00:00:00Z", "2026-09-23T03:00:00Z"))
    run = new_activity_count_run(gate, routes)
    return run.code == 0 and run.stdout == "2\n", run.summary()


def case_new_activity_count_not_a_number(gate):
    run = run_gate(gate, BASE_PR, None, base_routes(), arguments=[NEW_ACTIVITY_COUNT_OPTION, "6x7"])
    return (run.code == 2 and not run.calls
            and f"GATE COULD NOT RUN: {NEW_ACTIVITY_COUNT_OPTION} takes a pull request number and was given: 6x7\n"
            in run.stderr), run.summary()


def case_new_activity_count_reviews_unreadable(gate):
    routes = base_routes()
    routes["reviews:paginated"] = {"stdout_file": str(scratch_file("-channel.json", "")), "exit": 1,
                                   "stderr": "gh: HTTP 502\n"}
    run = new_activity_count_run(gate, routes)
    return (run.code == 2 and not run.stdout
            and f"GATE COULD NOT RUN: could not read the reviews of pull request {BASE_PR}" in run.stderr), run.summary()


def case_a1_pass_control(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes())
    sha = BASE_APPROVAL["commit_id"]
    # merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py takes the line after this one as the command, so
    # both lines are asserted whole.
    merge_lines = ("\nMERGE WITH THIS EXACT COMMAND:\n"
                   f"  gh pr merge {BASE_PR} --repo nedsnodes/nedsnodes --merge --delete-branch "
                   f"--match-head-commit {sha}\n")
    token_line = ("Run that command with GH_TOKEN set to the merge account's token, "
                  f"{run.home}/.config/nedsnodes/ned-review-merge.token, so the merge runs as "
                  "ned-review-merge.\n")
    return (passed_pinned_to(run, BASE_PR, sha) and merge_lines + token_line in run.stdout,
            run.summary())


# --- The no-sandbox test suites' notice ------------------------------------------
NO_SANDBOX_NOTICE_HEADING = "NO-SANDBOX TEST SUITES ON MAIN"
NO_SANDBOX_FAILED_RUN = {
    "passing_commit": "a" * 40,
    "last_run": {"commit": "b" * 40, "compared_with": "a" * 40, "started": "2026-11-03T23:00:00Z",
                 "ended": "2026-11-03T23:05:00Z", "result": "failed", "reason": None,
                 "failing_suites": [{"suite": "nn-systems/cold-read/tests/cold-read-grid-test.py",
                                     "log": "/home/nedlern/nedsnodes-logs/x.log"}],
                 "record": "/home/nedlern/nedsnodes-logs/x.txt", "follow_up_request_sent": None}}


def no_sandbox_state(**last_run_fields):
    state = json.loads(json.dumps(NO_SANDBOX_FAILED_RUN))
    state["last_run"].update(last_run_fields)
    return state


def gate_copy_whose_clone_is_no_repository(gate):
    """A failed run's notice runs git log on the clone beside the gate. Run on the checkout,
    that git log makes scripts/run-all-test-suites.py select this suite whenever any file
    is added; a copy's clone is a scratch directory."""
    return gate_copy(gate.read_text())


def case_no_sandbox_notice_for_a_failed_run_and_the_gate_still_passes(gate):
    run = run_gate(gate_copy_whose_clone_is_no_repository(gate), BASE_PR, BASE_HEAD,
                   base_routes(),
                   no_sandbox_suites_state=NO_SANDBOX_FAILED_RUN)
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and NO_SANDBOX_NOTICE_HEADING in run.stderr
            and "cold-read-grid-test.py" in run.stderr
            and "--record-follow-up-request-sent" in run.stderr), run.summary()


def case_no_sandbox_notice_leaves_a_refusal_a_refusal(gate):
    other = captured_value("nedschorus-nedschorus-636-pr-view-state.json", "headRefOid")
    run = run_gate(gate_copy_whose_clone_is_no_repository(gate), BASE_PR, other,
                   base_routes(),
                   no_sandbox_suites_state=NO_SANDBOX_FAILED_RUN)
    return (refused_with(run, BASE_PR, "head moved") and NO_SANDBOX_NOTICE_HEADING in run.stderr,
            run.summary())


def case_no_sandbox_notice_for_a_stopped_run(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   no_sandbox_suites_state=no_sandbox_state(
                       result="stopped", reason="git fetch origin failed: no network",
                       failing_suites=[]))
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and "stopped: git fetch origin failed: no network" in run.stderr), run.summary()


def case_no_sandbox_notice_for_an_unreadable_state_file(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   no_sandbox_suites_state="{not json")
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and "the state file cannot be read" in run.stderr), run.summary()


def case_no_sandbox_notice_shrinks_to_one_line_after_the_follow_up(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   no_sandbox_suites_state=no_sandbox_state(
                       follow_up_request_sent="2026-11-03T23:30:00Z"))
    notice = [line for line in run.stderr.splitlines() if NO_SANDBOX_NOTICE_HEADING in line]
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and len(notice) == 1 and "2026-11-03T23:30:00Z" in notice[0]
            and "cold-read-grid-test.py" not in run.stderr), run.summary()


def case_no_sandbox_notice_absent_after_a_passing_run_or_without_a_state_file(gate):
    passed_run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                          no_sandbox_suites_state=no_sandbox_state(result="passed",
                                                                   failing_suites=[]))
    no_file = run_gate(gate, BASE_PR, BASE_HEAD, base_routes())
    return (passed_pinned_to(passed_run, BASE_PR, BASE_APPROVAL["commit_id"])
            and passed_pinned_to(no_file, BASE_PR, BASE_APPROVAL["commit_id"])
            and "NO-SANDBOX" not in passed_run.stderr + no_file.stderr,
            passed_run.summary() + " / " + no_file.summary())


def case_no_sandbox_notice_program_failing_is_said_and_the_gate_goes_on(gate):
    """The program beside the gate is replaced by one that fails."""
    copy = gate_copy(gate.read_text())
    (copy.parent / NO_SANDBOX_SUITES_PROGRAM.name).write_text("raise SystemExit(3)\n")
    run = run_gate(copy, BASE_PR, BASE_HEAD, base_routes())
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and "--print-merge-gate-notice-of-last-failed-or-stopped-run failed" in run.stderr), run.summary()


FAILED_SUITES_NOTICE_HEADING = "FAILED TEST SUITES ON MAIN"
FAILED_SUITES_RECORD = {"scripts/broken-test.py": {"failed_tests": {"scripts/broken-test.py": {
    "commit": "b46d47c2bdbe0000000000000000000000000000",
    "last_failed_commit": "b46d47c2bdbe0000000000000000000000000000", "pull_request": "3899",
    "log": "/logs/broken-test.py.log", "failed_at": "2026-11-20T17:18:00Z",
    "repair_task_agent_seat": "MD-skills", "repair_task_id": 7}}}}


def case_failed_suites_notice_and_the_gate_still_passes(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   failed_suites_record=FAILED_SUITES_RECORD)
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and FAILED_SUITES_NOTICE_HEADING in run.stderr
            and "scripts/broken-test.py: failed at b46d47c2bdbe" in run.stderr
            and "repair task #7 on MD-skills's task list" in run.stderr), run.summary()


def case_failed_suites_notice_absent_without_a_record(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes())
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and FAILED_SUITES_NOTICE_HEADING not in run.stderr), run.summary()


def case_failed_suites_record_unreadable_is_said_and_the_gate_goes_on(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   failed_suites_record="not json")
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and "--print-merge-gate-notice failed" in run.stderr), run.summary()


def case_live_chain_merge_account_only_approval(gate):
    """PR 665 as the chain gates it: its one approval is ned-review-merge's own."""
    reviews = "nedschorus-nedschorus-665-reviews-channel-paginated.json"
    own = review(reviews, 5286200944)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-665-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(whole_channel_as_posted(reviews))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    run = run_gate(gate, "665", own["commit_id"], routes)
    return passed_pinned_to(run, "665", own["commit_id"]), run.summary()


def case_state_read_after_a_request_for_changes_posted_once_the_gate_began_refuses(gate):
    """PR 667 with ned-review-merge's later review turned into a request for changes, posted once
    the gate's first read of GitHub is answered. Read after the review channel, the state names it;
    read before, the state said APPROVED while the review channel moved reviewed-since past the request."""
    pin, own = BASE_APPROVAL, review(BASE_REVIEWS, 5286364766)
    decision = captured_value("nedschorus-nedschorus-643-pr-view-state.json", "reviewDecision")
    state_file = lambda **fields: str(arranged_state(
        "nedschorus-nedschorus-667-pr-view-state.json", mergeStateStatus=CLEAN, **fields))
    before = channel_prefix(BASE_REVIEWS, pin["id"])
    after = channel_prefix(BASE_REVIEWS, own["id"],
                           {own["id"]: {"state": decision, "body": POSTED_REQUEST_BODY}})
    routes = {"state": {"stdout_file": state_file(),
                        "after_route_served": {"route": "reviews:paginated", "stdout_file": state_file(reviewDecision=decision)}},
              "reviews:paginated": {"stdout_file": str(before),
                                    "after_route_served": {"route": "state", "stdout_file": str(after)}},
              "reviews:first-page": {"stdout_file": str(before)}}
    routes.update(review_comments_routes(POSTED_REQUEST_COMMENTS))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    run = run_gate(gate, "667", pin["commit_id"], routes)
    return decision == "CHANGES_REQUESTED" and refused_with(
        run, "667", f"reviewDecision is {decision}, not APPROVED"), run.summary()


def review_posted_after_the_state_read_routes(state, body):
    """The base, with PR 667's later review turned into mac-claude's review in state, with body, posted once
    the gate's state read is answered; reviewDecision stays APPROVED, as a review that does not change it leaves it."""
    own = review(BASE_REVIEWS, 5286364766)
    routes = base_routes()
    after = channel_prefix(BASE_REVIEWS, own["id"],
                           {own["id"]: {"state": state, "body": body, "user": {"login": "mac-claude"}}})
    routes["reviews:paginated"]["after_route_served"] = {"route": "state", "stdout_file": str(after)}
    return routes


BETWEEN_READS_REFUSAL = "a review was posted or edited on pull request 667 while the gate was reading it"


def case_body_only_commented_review_posted_between_the_reads_refuses(gate):
    """A body-only COMMENTED review, the way mac-claude's request for changes reaches GitHub, posted between the
    gate's first review read and its state read, changes no reviewDecision: the second review read sees it."""
    routes = review_posted_after_the_state_read_routes("COMMENTED", "REQUEST_CHANGES: the merge drops a check.")
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], routes)
    return refused_with(run, BASE_PR, BETWEEN_READS_REFUSAL), run.summary()


def case_request_for_changes_posted_between_the_reads_without_a_decision_change_refuses(gate):
    """A CHANGES_REQUESTED review posted between the gate's first review read and its state read, which the state
    read does not yet show: the second review read sees it."""
    routes = review_posted_after_the_state_read_routes("CHANGES_REQUESTED", "The merge drops a check.")
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], routes)
    return refused_with(run, BASE_PR, BETWEEN_READS_REFUSAL), run.summary()


def case_merge_account_draft_review_started_between_the_reads_passes(gate):
    """The merge account starts a draft review between the gate's first review read and its state read. GitHub
    returns that PENDING row, which has no submitted_at, to the merge account in the second read only; the
    pull request is ready, so the gate passes."""
    routes = base_routes()
    items = channel_items(Path(routes["reviews:paginated"]["stdout_file"]))
    draft = {"id": 9000000001, "state": "PENDING", "body": "", "commit_id": BASE_APPROVAL["commit_id"],
             "user": {"login": "ned-review-merge"}}
    after = scratch_file("-channel.json", json.dumps(items + [draft]))
    routes["reviews:paginated"]["after_route_served"] = {"route": "state", "stdout_file": str(after)}
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], routes)
    return passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"]), run.summary()


def case_merge_account_draft_review_open_in_both_reads_passes(gate):
    """The merge account has a draft review open before the gate starts, so both of the gate's review reads return
    its PENDING row, which has no submitted_at; the pull request is ready, so the gate passes."""
    routes = base_routes()
    items = channel_items(Path(routes["reviews:paginated"]["stdout_file"]))
    draft = {"id": 9000000001, "state": "PENDING", "body": "", "commit_id": BASE_APPROVAL["commit_id"],
             "user": {"login": "ned-review-merge"}}
    routes["reviews:paginated"]["stdout_file"] = str(scratch_file("-channel.json", json.dumps(items + [draft])))
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], routes)
    return passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"]), run.summary()


REVIEW_CHANNEL_FILTER = '[.[][] | select(.state != "PENDING")]'
REVIEWS_UNCHANGED_FILTER = "map([.[] | [.id, .state, .submitted_at, .body]] | sort) | .[0] == .[1]"
REVIEW_CHANNEL_UNPARSABLE = "GATE COULD NOT RUN: could not parse the review channel\n"


def case_review_channel_page_jq_cannot_filter_followed_by_one_it_can_could_not_run(gate):
    """The reviews response's first page holds a row jq cannot filter and a later page is whole: the read fails as a
    whole, so the gate never counts activity without that page's reviews."""
    routes = base_routes()
    paginated = Path(routes["reviews:paginated"]["stdout_file"])
    routes["reviews:paginated"]["stdout_file"] = str(scratch_file("-channel.json", "[false]\n" + paginated.read_text()))
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], routes)
    return could_not_run_after_gh(run, BASE_PR, REVIEW_CHANNEL_UNPARSABLE, JQ_ERROR_ABOVE,
                                  f"\n{RERUN_ONCE_JQ}\n"), run.summary()


def case_review_channel_filter_failing_could_not_run(gate):
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], base_routes(), jq_failing_filter=REVIEW_CHANNEL_FILTER)
    return could_not_run_after_gh(run, BASE_PR, REVIEW_CHANNEL_UNPARSABLE, JQ_ERROR_ABOVE,
                                  f"\n{RERUN_ONCE_JQ}\n"), run.summary()


def case_review_reads_comparison_failing_could_not_run(gate):
    """A jq that dies while comparing the two review reads is reported as a failed parse, never as a review posted
    or edited between the reads."""
    run = run_gate(gate, BASE_PR, BASE_APPROVAL["commit_id"], base_routes(),
                   jq_failing_filter=REVIEWS_UNCHANGED_FILTER)
    return (could_not_run_after_gh(run, BASE_PR, REVIEW_CHANNEL_UNPARSABLE, JQ_ERROR_ABOVE, f"\n{RERUN_ONCE_JQ}\n")
            and BETWEEN_READS_REFUSAL not in run.stderr), run.summary()


def case_live_chain_second_approval_by_merge_account(gate):
    """PR 667 as the chain gates it: mac-claude approved, then ned-review-merge,
    and reviewed-since is ned-review-merge's approval."""
    own = review(BASE_REVIEWS, 5286364766)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-667-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(whole_channel_as_posted(BASE_REVIEWS))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    run = run_gate(gate, "667", own["commit_id"], routes)
    return passed_pinned_to(run, "667", own["commit_id"]), run.summary()


PR_687_REVIEWS = "nedschorus-nedschorus-687-reviews-channel-paginated.json"


def pr_687_routes():
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-687-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(captured_channel_routes("reviews", "nedschorus-nedschorus-687-reviews-channel"))
    routes.update(captured_channel_routes("inline", "nedschorus-nedschorus-687-inline-channel"))
    routes.update(captured_channel_routes("issue", "nedschorus-nedschorus-687-issue-channel"))
    return routes


def case_live_chain_merge_account_opened_the_pull_request(gate):
    """PR 687 as the chain gates it: the merge account opened it, so it cannot
    approve. mac-claude approved (the pin), then the merge account posted its
    required COMMENTED review, and reviewed-since is that review."""
    pin = review(PR_687_REVIEWS, 5297823520)
    run = run_gate(gate, "687", pin["commit_id"], pr_687_routes())
    return passed_pinned_to(run, "687", pin["commit_id"]), run.summary()


def case_lane_662_merge_accounts_own_approval_is_not_new_activity(gate):
    """PR 662: its pin is the merge account's own approval, and reviewed-since is
    that approval's own second, so the approval is not counted as new."""
    reviews = "nedschorus-nedschorus-662-reviews-channel-paginated.json"
    own = review(reviews, 5285715840)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-662-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(whole_channel_as_posted(reviews))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    run = run_gate(gate, "662", own["commit_id"], routes)
    return passed_pinned_to(run, "662", own["commit_id"]), run.summary()


PR_722_REVIEWS = "nedschorus-nedschorus-722-reviews-channel-paginated.json"
PR_722_PIN = 5331934885          # mac-claude's approval, 20:31:51Z
PR_722_OWN_REVIEW = 5331991574   # ned-review-merge's COMMENTED review, 20:43:02Z


def pr_722_routes():
    """PR 722 as merge-lane-2 gated it: the review channel through the merge
    account's COMMENTED review, before the body-only review it then posted to get
    past the gate; the inline channel holds that review's three comments, all
    stamped 20:43:03Z."""
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-722-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(channel_routes("reviews", channel_prefix(PR_722_REVIEWS, PR_722_OWN_REVIEW)))
    routes.update(captured_channel_routes("inline", "nedschorus-nedschorus-722-inline-channel"))
    routes.update(captured_channel_routes("issue", "nedschorus-nedschorus-722-issue-channel"))
    return routes


def case_lane_722_merge_accounts_inline_comments_stamped_a_second_later(gate):
    """reviewed-since is the merge account's own review, later than the pin. Its
    inline comments are read at that review's time, so they are not new."""
    pin = review(PR_722_REVIEWS, PR_722_PIN)
    run = run_gate(gate, "722", pin["commit_id"], pr_722_routes())
    return passed_pinned_to(run, "722", pin["commit_id"]), run.summary()


def case_lane_5284_another_accounts_approval_with_an_inline_comment_at_its_own_second(gate):
    """PR 5284 as captured: its one review is mac-claude's approval, the pin, whose one
    inline comment is stamped at the approval's own second, and the merge account
    never reviewed it. reviewed-since is the pin, so the comment is not new."""
    reviews = "nedsnodes-nedsnodes-5284-reviews-channel-paginated.json"
    pin = review(reviews, 6087877283)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedsnodes-nedsnodes-5284-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(captured_channel_routes("reviews", "nedsnodes-nedsnodes-5284-reviews-channel"))
    routes.update(captured_channel_routes("inline", "nedsnodes-nedsnodes-5284-inline-channel"))
    routes.update(captured_channel_routes("issue", "nedsnodes-nedsnodes-5284-issue-channel"))
    run = run_gate(gate, "5284", pin["commit_id"], routes)
    return (passed_pinned_to(run, "5284", pin["commit_id"])
            and f"no new channel activity since {pin['submitted_at']}" in run.stdout), run.summary()


PYTORCH_114309_REVIEWS = "pytorch-pytorch-114309-reviews-channel-paginated.json"
PYTORCH_114309_INLINE = "pytorch-pytorch-114309-inline-channel-paginated.json"
PYTORCH_114309_PIN = 1782038232              # malfet's approval, 2023-12-14T15:16:51Z
PYTORCH_114309_PIN_COMMENTS = (1426852272, 1426857166)   # both updated 15:16:52Z
PYTORCH_114309_COMMENT_AFTER_THE_PIN = 1427016379        # xinyazhang's, 17:20:06Z


def pytorch_114309_at_the_pin_routes(changed_inline_fields=None):
    """pytorch 114309's review and inline channels as they stood when malfet's
    approval, the pin, was posted: each through that review's last item. No
    comment in the inline slice has a latest timestamp after the pin except the
    pin's own two."""
    routes = {"state": {"stdout_file": str(arranged_state(
        "pytorch-pytorch-114309-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(channel_routes("reviews", channel_prefix(PYTORCH_114309_REVIEWS,
                                                           PYTORCH_114309_PIN)))
    routes.update(channel_routes("inline", channel_prefix(
        PYTORCH_114309_INLINE, PYTORCH_114309_PIN_COMMENTS[-1], changed_inline_fields)))
    routes.update(QUIET_ISSUE)
    return routes


def case_pytorch_114309_pins_inline_comments_stamped_a_second_later(gate):
    """Another account's pin, reviewed-since at the pin: its two comments,
    created minutes earlier and updated a second after it, are not new."""
    pin = review(PYTORCH_114309_REVIEWS, PYTORCH_114309_PIN)
    run = run_gate(gate, "114309", pin["commit_id"], pytorch_114309_at_the_pin_routes())
    return passed_pinned_to(run, "114309", pin["commit_id"]), run.summary()


def case_f6_pins_inline_comment_edited_after_since(gate):
    """The same, with one of the pin's comments edited after reviewed-since: only
    its updated_at is changed, to the next captured comment's. It is new."""
    pin = review(PYTORCH_114309_REVIEWS, PYTORCH_114309_PIN)
    edited_at = next(item["updated_at"] for item in channel_items(captured(PYTORCH_114309_INLINE))
                     if item["id"] == PYTORCH_114309_COMMENT_AFTER_THE_PIN)
    routes = pytorch_114309_at_the_pin_routes(
        {PYTORCH_114309_PIN_COMMENTS[-1]: {"updated_at": edited_at}})
    run = run_gate(gate, "114309", pin["commit_id"], routes)
    return refused_with(run, "114309", "1 inline comment(s) posted or edited since"), run.summary()


PYTORCH_114309_JEFFDAILY_APPROVAL = 1765857867   # 2023-12-05T18:35:06Z, the approval before drisspg's review
PYTORCH_114309_DRISSPG_REVIEW = 1765876183       # COMMENTED, 18:46:23Z
PYTORCH_114309_DRISSPG_COMMENT = 1416139464      # that review's one comment, updated 18:46:24Z


def case_pytorch_114309_another_accounts_review_keeps_its_comments_time(gate):
    """The review and inline channels through drisspg's COMMENTED review and its
    comment, with jeffdaily's approval, the pin, given that review's second as its
    submitted_at, so reviewed-since is 18:46:23Z and the comment is a second later.
    drisspg is neither the pin nor the merge account, so the comment keeps its own
    time and is counted."""
    pin = review(PYTORCH_114309_REVIEWS, PYTORCH_114309_JEFFDAILY_APPROVAL)
    drisspg_at = review(PYTORCH_114309_REVIEWS, PYTORCH_114309_DRISSPG_REVIEW)["submitted_at"]
    routes = {"state": {"stdout_file": str(arranged_state(
        "pytorch-pytorch-114309-pr-view-state.json", headRefOid=pin["commit_id"], mergeStateStatus=CLEAN))}}
    routes.update(channel_routes("reviews", channel_prefix(
        PYTORCH_114309_REVIEWS, PYTORCH_114309_DRISSPG_REVIEW,
        {PYTORCH_114309_JEFFDAILY_APPROVAL: {"submitted_at": drisspg_at}})))
    routes.update(channel_routes("inline", channel_prefix(PYTORCH_114309_INLINE, PYTORCH_114309_DRISSPG_COMMENT)))
    routes.update(QUIET_ISSUE)
    run = run_gate(gate, "114309", pin["commit_id"], routes)
    return refused_with(run, "114309", f"1 inline comment(s) posted or edited since {drisspg_at}"), run.summary()


def newest_on_first_page(stem):
    return max(max(item["created_at"], item.get("updated_at") or "")
               for item in channel_items(captured(f"{stem}-first-page-only.json")))


def case_b1_inline_beyond_first_page(gate):
    # The pin's submitted_at is changed to the newest timestamp on the captured
    # first page, so every new comment is on page two: 24 of them.
    stem = "pytorch-pytorch-114309-inline-channel"
    routes = base_routes(pin_fields={"submitted_at": newest_on_first_page(stem)})
    routes.update(captured_channel_routes("inline", stem))
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return refused_with(run, BASE_PR, "24 inline comment(s) posted or edited since"), run.summary()


def case_b1_issue_beyond_first_page(gate):
    stem = "pytorch-pytorch-114309-issue-channel"
    since = newest_on_first_page(stem)
    routes = base_routes(pin_fields={"submitted_at": since})
    routes.update(captured_channel_routes("issue", stem))
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return since == "2023-12-13T22:18:59Z" and refused_with(
        run, BASE_PR, f"21 issue comment(s) posted or edited since {since} -- read them before merging\n",
        f"\nRead everything posted or edited since {since} (reviewed-since: the later of the approving "
        "review the gate pins and ned-review-merge's latest review): ", *NEW_ACTIVITY_LINES), run.summary()


def case_b1_reviews_beyond_first_page(gate):
    # The pin, malfet's approval, is index 49, and xinyazhang's COMMENTED review
    # after it is index 50, on page two. Only the merge account's reviews move
    # reviewed-since past the pin, so the later review by another account counts.
    pin = review(PYTORCH_114309_REVIEWS, PYTORCH_114309_PIN)
    routes = {"state": {"stdout_file": str(arranged_state(
        "pytorch-pytorch-114309-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(captured_channel_routes("reviews", "pytorch-pytorch-114309-reviews-channel"))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    head = captured_value("pytorch-pytorch-114309-pr-view-state.json", "headRefOid")
    run = run_gate(gate, "114309", head, routes)
    return refused_with(run, "114309", f"1 review(s) posted or edited since {pin['submitted_at']} -- read them before merging\n",
                        *NEW_ACTIVITY_LINES), run.summary()


def case_b2_pin_beyond_first_page(gate):
    # The head's approvals are indices 39-41; page one holds only an older
    # approval of another commit, at index 23.
    reviews = "pytorch-pytorch-190902-reviews-channel-paginated.json"
    pin = review(reviews, 4887265721)
    routes = {"state": {"stdout_file": str(arranged_state(
        "pytorch-pytorch-190902-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(captured_channel_routes("reviews", "pytorch-pytorch-190902-reviews-channel"))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    head = captured_value("pytorch-pytorch-190902-pr-view-state.json", "headRefOid")
    run = run_gate(gate, "190902", head, routes)
    return passed_pinned_to(run, "190902", pin["commit_id"]), run.summary()


PR_636_REVIEWS = "nedschorus-nedschorus-636-reviews-channel-paginated.json"


def case_b6_merge_accounts_posted_request_for_changes_before_a_later_approval(gate):
    # 636's channel as it stood after mac-claude approved 88faccd0: the review
    # before it is ned-review-merge's CHANGES_REQUESTED, given the posting
    # program's marks, so the gate reads its comments and finds them.
    pin = review(PR_636_REVIEWS, 5285938045)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-636-pr-view-state.json",
        headRefOid=pin["commit_id"], mergeStateStatus=CLEAN))}}
    routes.update(channel_routes("reviews", channel_prefix(PR_636_REVIEWS, pin["id"], as_posted(PR_636_REVIEWS, pin["id"]))))
    routes.update(review_comments_routes(POSTED_REQUEST_COMMENTS))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    run = run_gate(gate, "636", pin["commit_id"], routes)
    return passed_pinned_to(run, "636", pin["commit_id"]), run.summary()


def cli_14475_routes():
    routes = {"state": {"stdout_file": str(captured("cli-cli-14475-pr-view-state.json"))}}
    routes.update(captured_channel_routes("reviews", "cli-cli-14475-reviews-channel"))
    routes.update(captured_channel_routes("inline", "cli-cli-14475-inline-channel"))
    routes.update(captured_channel_routes("issue", "cli-cli-14475-issue-channel"))
    return routes


def case_c1_token_file_missing(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   token=None)
    return could_not_run_before_gh(run, "could not read the merge account's token", *TOKEN_LINES), run.summary()


def case_c2_token_file_empty(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   token="")
    return could_not_run_before_gh(run, "is empty\n", *TOKEN_LINES), run.summary()


def case_d1_jq_absent(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   path_override=lambda stand_in_dir: str(stand_in_dir))
    return could_not_run_before_gh(
        run, "jq is not on PATH",
        "\nIf jq is not installed on this machine, tell the user this message.\n"), run.summary()


def case_d1_gh_absent(gate):
    # A PATH holding jq alone: the gh stand-in is not on it.
    jq_only = Path(tempfile.mkdtemp(dir=scratch))
    (jq_only / "jq").symlink_to(shutil.which("jq"))
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   path_override=lambda stand_in_dir: str(jq_only))
    return could_not_run_before_gh(
        run, "GATE COULD NOT RUN: gh is not on PATH. Put gh on PATH, then rerun the gate.\n",
        "\nIf gh is not installed on this machine, tell the user this message.\n"), run.summary()


def case_d0_wrong_argument_count(gate):
    """The form callers used before the gate worked out reviewed-since itself: a third
    argument, the time."""
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   arguments=[BASE_PR, BASE_HEAD, BASE_APPROVAL["submitted_at"]])
    return could_not_run_before_gh(
        run, "GATE COULD NOT RUN: merge-gate.sh takes exactly two arguments and was given 3.\n",
        "\nCall it as: scripts/merge-gate.sh <pull request number> <the nn-head-commit, all 40 "
        "characters>\n",
        "\nIf your third argument is a reviewed-since time, leave it out: the gate works "
        "reviewed-since out from the pull request's reviews.\n"), run.summary()


def case_d2_abbreviated_expected(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD[:8], base_routes())
    return could_not_run_before_gh(run, "is 8 characters, not 40", full_hash_line(BASE_PR)), run.summary()


def case_d3_expected_not_hex(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD.upper(), base_routes())
    return could_not_run_before_gh(run, "not a full 40-character hex sha", full_hash_line(BASE_PR)), run.summary()


def case_e1_no_approval(gate):
    routes = {"state": {"stdout_file": str(captured("nedschorus-nedschorus-636-pr-view-state.json"))}}
    routes.update(channel_routes("reviews", channel_prefix(PR_636_REVIEWS, 5285920906)))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    head = captured_value("nedschorus-nedschorus-636-pr-view-state.json", "headRefOid")
    run = run_gate(gate, "636", head, routes)
    return refused_with(
        run, "636",
        "GATE REFUSED (#636): no APPROVED review found; the gate prints a merge command only for a "
        "commit an approving review covers.\n",
        "\nIf the nn-head-commit has not been reviewed yet, commission its review, and run the gate "
        "again once the nn-head-commit is approved.\n",
        "\nIf its review found a defect, do not merge until the defect is fixed and the new "
        "nn-head-commit is approved.\n",
        "\nIf its review found no defect, approve the nn-head-commit as an account other than the pull "
        "request's author: the merge account, or mac-claude when the merge account opened the pull "
        "request. Then run the gate again.\n"), run.summary()


def case_e2_head_moved(gate):
    other = captured_value("nedschorus-nedschorus-636-pr-view-state.json", "headRefOid")
    run = run_gate(gate, BASE_PR, other, base_routes())
    return refused_with(
        run, BASE_PR,
        f"head moved: you passed {other}, and the nn-head-commit is now {BASE_HEAD}.\n",
        f"\nIf an approving review covers {BASE_HEAD}, run the gate again with {BASE_HEAD} as the "
        "expected nn-head-commit.\n",
        f"\nOtherwise, have {BASE_HEAD} reviewed and approved, then run the gate again the same way.\n"
    ), run.summary()


def case_e3_approval_covers_another_commit(gate):
    pin = review(PR_636_REVIEWS, 5285938045)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-636-pr-view-state.json", mergeStateStatus=CLEAN))}}
    routes.update(channel_routes("reviews", channel_prefix(PR_636_REVIEWS, pin["id"], as_posted(PR_636_REVIEWS, pin["id"]))))
    routes.update(review_comments_routes(POSTED_REQUEST_COMMENTS))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    head = captured_value("nedschorus-nedschorus-636-pr-view-state.json", "headRefOid")
    run = run_gate(gate, "636", head, routes)
    return refused_with(
        run, "636", f"the approval covers {pin['commit_id']} but the nn-head-commit is now {head}.\n",
        f"\nHave {head} reviewed, and approved by an account other than the pull request's author, "
        "then run the gate again.\n"), run.summary()


def case_e4_draft(gate):
    draft = captured_value("cli-cli-14507-pr-view-state.json", "isDraft")
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(isDraft=draft))
    return draft is True and refused_with(
        run, BASE_PR,
        "pull request is a draft pull request, which its author has marked as not ready to merge.\n",
        "\nAsk the pull request's author whether it is ready, through the pull request's agent-seat "
        "or on the pull request.\n",
        "\nUntil the author marks it ready for review, do not merge it; then run the gate again.\n"
    ), run.summary()


def case_e5_review_decision_not_approved(gate):
    decision = captured_value("nedschorus-nedschorus-643-pr-view-state.json", "reviewDecision")
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(reviewDecision=decision))
    return decision == "CHANGES_REQUESTED" and refused_with(
        run, BASE_PR,
        f"reviewDecision is {decision}, not APPROVED, so GitHub does not count this pull request "
        "as approved.\n",
        "\nA review requesting changes still stands.\n",
        "\nIf its findings have been fixed, or answered with a reason that shows they do not hold, "
        "dismiss that review with a reason naming the fix or the answer, then run the gate again.\n",
        "\nOtherwise, do not merge.\n"), run.summary()


def case_e5_review_decision_review_required(gate):
    decision = captured_value("cli-cli-14507-pr-view-state.json", "reviewDecision")
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(reviewDecision=decision))
    return decision == "REVIEW_REQUIRED" and refused_with(
        run, BASE_PR, f"reviewDecision is {decision}, not APPROVED",
        "\nGitHub's rules on main require an approving review it has not counted: get one, then "
        "run the gate again.\n"), run.summary()


MERGE_STATE_LINES = {
    "UNKNOWN": "UNKNOWN: GitHub has not computed it, or the pull request is already merged or "
               "closed. If the pull request is open, run the gate again in a minute; if it still "
               "reads UNKNOWN five minutes later, tell the user this message.",
    "DIRTY": "DIRTY: the branch conflicts with main. Tell the pull request's author; the author "
             "clears the conflict as CLAUDE.md says, and the new nn-head-commit then needs its own "
             "approving review.",
    "BLOCKED": "BLOCKED: a branch rule on main blocks the merge, such as a required check that "
               "failed or is still running. Read the pull request's checks on GitHub: if one is "
               "running, run the gate again when it finishes; if one failed, tell the pull "
               "request's author; if you find no cause, tell the user this message.",
}


def merge_state_refused(run, merge_state):
    # The first line stays whole: merge-lane-pull-request-merge-through-merge-gate-with-stacked-pull-request-retarget.py retries on its UNKNOWN form.
    return refused_with(run, BASE_PR,
                        f"GATE REFUSED (#{BASE_PR}): mergeStateStatus is {merge_state}\n",
                        f"\n{MERGE_STATE_LINES[merge_state]}\n")


def case_e6_merge_state(gate, state_capture, expected_value):
    merge_state = captured_value(state_capture, "mergeStateStatus")
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(mergeStateStatus=merge_state))
    return merge_state == expected_value and merge_state_refused(run, merge_state), run.summary()


def case_e6_dirty(gate):
    return case_e6_merge_state(gate, "nedschorus-nedschorus-600-pr-view-state.json", "DIRTY")


def case_e6_blocked(gate):
    return case_e6_merge_state(gate, "nedschorus-nedschorus-643-pr-view-state.json", "BLOCKED")


def case_e6_unknown_as_captured(gate):
    # A merged pull request's state as GitHub returned it, unarranged.
    routes = base_routes()
    routes["state"] = {"stdout_file": str(captured("nedschorus-nedschorus-667-pr-view-state.json"))}
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return merge_state_refused(run, "UNKNOWN"), run.summary()


def e7_run(gate):
    head = captured_value("cli-cli-14475-pr-view-state.json", "headRefOid")
    return run_gate(gate, "14475", head, cli_14475_routes())


def case_e7_new_inline_comments(gate):
    # Every value as captured: two inline comments after the approval.
    run = e7_run(gate)
    return refused_with(run, "14475", "inline comment(s) posted or edited since",
                        "\nRead everything posted or edited since ", *NEW_ACTIVITY_LINES), run.summary()


def case_e10_stamped_exactly_since_is_not_new(gate):
    # Four of cli/cli 14475's inline comments were updated at the approval's own
    # second; counting them would make the refusal read 6, not 2.
    run = e7_run(gate)
    return refused_with(run, "14475", "2 inline comment(s) posted or edited since"), run.summary()


def case_e9_gh_fails(gate):
    routes = base_routes()
    not_found = captured("nedschorus-nedschorus-999999-reviews-channel-not-found.json")
    record = capture_record_entry(not_found.name)
    for key in ("reviews:paginated", "reviews:first-page"):
        routes[key] = {"stdout_file": str(not_found), "exit": record["exit_code"],
                       "stderr": record["stderr"]}
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return (record["exit_code"] != 0
            and could_not_run_after_gh(
                run, BASE_PR,
                f"GATE COULD NOT RUN: could not read the reviews of pull request {BASE_PR}; any "
                "error gh printed is just above this line.\n", f"\n{RERUN_ONCE_GH}\n")), run.summary()


def case_e9_state_read_fails(gate):
    routes = base_routes()
    not_found = captured("nedschorus-nedschorus-999999-reviews-channel-not-found.json")
    record = capture_record_entry(not_found.name)
    routes["state"] = {"stdout_file": str(not_found), "exit": record["exit_code"],
                       "stderr": record["stderr"]}
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return (record["exit_code"] != 0
            and could_not_run_after_gh(
                run, BASE_PR,
                f"GATE COULD NOT RUN: could not read pull request {BASE_PR}'s state; any error gh "
                "printed is just above this line.\n",
                "\nIf gh's error says the pull request was not found, check the number you passed, "
                "then run the gate again.\n",
                "\nOtherwise run the gate again once; if it fails the same way, tell the user this "
                "message and gh's error.\n")), run.summary()


def case_e8_state_unparsable(gate):
    # gh pr view exits 0 but prints what jq cannot read as the state: here a
    # captured channel, a list, which has no field to read.
    routes = base_routes()
    routes["state"] = {"stdout_file": str(captured("nedschorus-nedschorus-665-inline-channel-paginated.json"))}
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return could_not_run_after_gh(
        run, BASE_PR, f"GATE COULD NOT RUN: could not parse pull request {BASE_PR}'s state\n",
        JQ_ERROR_ABOVE, f"\n{RERUN_ONCE_JQ}\n"), run.summary()


def comment_channel_failing_after_its_first_page(gate, channel, first_page_capture, reason):
    # gh --paginate prints the pages it has read, then exits non-zero when a later
    # page fails. What it printed here is pytorch 114309's captured first page; the
    # exit status and stderr are the captured 404's. reviewed-since is the base
    # approval, years after every comment on that page, so the partial read counts
    # nothing new and only the channel's status check can refuse.
    record = capture_record_entry("nedschorus-nedschorus-999999-reviews-channel-not-found.json")
    routes = base_routes()
    routes[f"{channel}:paginated"] = {"stdout_file": str(captured(first_page_capture)),
                                      "exit": record["exit_code"], "stderr": record["stderr"]}
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    return (record["exit_code"] != 0
            and could_not_run_after_gh(run, BASE_PR, reason, f"\n{RERUN_ONCE_GH}\n")), run.summary()


def case_e9_inline_channel_fails_after_its_first_page(gate):
    return comment_channel_failing_after_its_first_page(
        gate, "inline", "pytorch-pytorch-114309-inline-channel-first-page-only.json",
        f"could not read the inline comments of pull request {BASE_PR}; any error gh printed is "
        "just above this line.\n")


def case_e9_issue_channel_fails_after_its_first_page(gate):
    return comment_channel_failing_after_its_first_page(
        gate, "issue", "pytorch-pytorch-114309-issue-channel-first-page-only.json",
        f"could not read the issue comments of pull request {BASE_PR}; any error gh printed is "
        "just above this line.\n")


# Each in the form that gh command prints it.
GH_API_GATEWAY_ERROR = "gh: Gateway Timeout (HTTP 504)\n"
GH_PR_VIEW_GATEWAY_ERROR = "HTTP 502: 502 Bad Gateway (https://api.github.com/graphql)\n"
GH_API_UNAUTHORIZED_ERROR = "gh: Bad credentials (HTTP 401)\n"


def case_every_read_failing_once_with_a_gateway_error_is_run_once_more(gate):
    pin, routes = pr_636_request_routes(as_posted(PR_636_REVIEWS, 5285938045),
                                        review_comments_routes(POSTED_REQUEST_COMMENTS))
    description = json.loads(captured("nedschorus-nedschorus-1363-pr-view-body.json").read_text())
    description["body"] += f"\n\n{NOT_FIXED_WITH_FOLLOW_UP}"
    routes["body"] = {"stdout_file": str(scratch_file("-body.json", json.dumps(description)))}
    routes.update(link_route("open issue"))
    reads = ["state", "body", *(key for key in routes if key.startswith("link ")),
             *(f"{channel}:paginated" for channel in ("reviews", "review-comments", "inline", "issue"))]
    for key in reads:
        # Put before the second try's output, this page cut off partway is not JSON.
        routes[key] = {**routes[key], "first_call_fails_after_printing": (
            '[{"id": 1, "body": "cut', GH_PR_VIEW_GATEWAY_ERROR if key in ("state", "body") else GH_API_GATEWAY_ERROR)}
    run = run_gate(gate, "636", pin["commit_id"], routes)
    calls = [call["argv"] for call in run.calls]
    # The review channel's second read, after the state, answers at its first try, so it is the one read not paired.
    review_reads = [index for index, argv in enumerate(calls) if argv[1].endswith("/reviews")]
    paired = calls[:review_reads[2]] + calls[review_reads[2] + 1:] if len(review_reads) == 3 else calls
    return (passed_pinned_to(run, "636", pin["commit_id"]) and len(reads) == 7 and len(review_reads) == 3
            and paired[::2] == paired[1::2] and len(paired) == 14), run.summary()


def inline_channel_always_failing(gate, error):
    """Return the gate's run with the inline channel read failing with error on every try, whether it could not
    run, and the number of tries."""
    routes = base_routes()
    routes["inline:paginated"] = {"stdout_file": str(scratch_file("-channel.json", "[]")), "exit": 1, "stderr": error}
    run = run_gate(gate, BASE_PR, BASE_HEAD, routes)
    could_not_run = could_not_run_after_gh(
        run, BASE_PR, f"{error}GATE COULD NOT RUN: could not read the inline comments of pull request {BASE_PR}; "
        "any error gh printed is just above this line.\n", f"\n{RERUN_ONCE_GH}\n")
    tries = sum(call["argv"][1].endswith("/comments") and "/pulls/" in call["argv"][1] for call in run.calls)
    return run, could_not_run, tries


def case_a_read_failing_twice_with_a_gateway_error_could_not_run(gate):
    run, could_not_run, tries = inline_channel_always_failing(gate, GH_API_GATEWAY_ERROR)
    return could_not_run and tries == 2 and run.stderr.count("HTTP 504") == 1, run.summary()


def case_a_read_failing_with_another_error_is_not_run_again(gate):
    run, could_not_run, tries = inline_channel_always_failing(gate, GH_API_UNAUTHORIZED_ERROR)
    return could_not_run and tries == 1, run.summary()


def case_fa_chain_line_passes_a_pass(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   wrapper=CHAIN_GATE_LINE)
    return run.code == 0 and "GATE REFUSED; not merging" not in run.stdout, run.summary()


def case_fa_chain_line_stops_on_a_refusal(gate):
    other = captured_value("nedschorus-nedschorus-636-pr-view-state.json", "headRefOid")
    run = run_gate(gate, BASE_PR, other, base_routes(), wrapper=CHAIN_GATE_LINE)
    return run.code == 1 and "GATE REFUSED; not merging" in run.stdout, run.summary()


def case_fa_chain_line_stops_when_the_gate_could_not_run(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   token=None, wrapper=CHAIN_GATE_LINE)
    return (run.code == 1 and "GATE REFUSED; not merging" in run.stdout
            and "GATE COULD NOT RUN" in run.stderr), run.summary()



DESCRIPTION_REFUSAL_LINES = (
    f"GATE REFUSED (#{BASE_PR}): the pull request's description has no line beginning "
    "\"#root_cause\", \"#root_cause_not_fixed\" or \"#no_defect_fixed\", so it does not say whether "
    "the pull request fixes a defect and, if it does, whether the change removes the defect's "
    "root cause.\n",
    "\nHave the pull request's author add one of these lines to the description, starting the "
    "line with the hashtag, which may follow a bullet and may be in bold type: \"#root_cause\" and "
    "the root cause the change removes; \"#root_cause_not_fixed\" and the root cause that stays, "
    "or that none was found, with the reason; or \"#no_defect_fixed\" when the pull request fixes "
    "no defect.\n",
    "\nEditing the description needs no new commit. Once the description has the line, run the "
    "gate again.\n")


def description_run(gate, body_file, **route):
    routes = base_routes()
    routes["body"] = dict(route, stdout_file=str(body_file))
    return run_gate(gate, BASE_PR, BASE_HEAD, routes)


def description_passes(gate, body_file):
    run = description_run(gate, body_file)
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and any(call["argv"][:2] == ["pr", "view"] and "body" in call["argv"]
                    for call in run.calls)), run.summary()


def description_refused(gate, body_file):
    run = description_run(gate, body_file)
    return refused_with(run, BASE_PR, *DESCRIPTION_REFUSAL_LINES), run.summary()


FOLLOW_UP_LINK = "https://github.com/nedsnodes/nedsnodes/issues/1154"
LINK_STATES = {
    "open issue": "nedschorus-nedschorus-1154-issue-view-open-issue.json",
    "issue closed as completed": "nedschorus-nedschorus-1585-issue-view-issue-closed-completed.json",
    "issue closed as not planned": "nedschorus-nedschorus-735-issue-view-issue-closed-not-planned.json",
    "open pull request": "nedschorus-nedschorus-1636-issue-view-open-pull-request.json",
    "merged pull request": "nedschorus-nedschorus-1724-issue-view-merged-pull-request.json",
    "pull request closed unmerged": "nedschorus-nedschorus-1639-issue-view-pull-request-closed-unmerged.json",
    "not found": "nedschorus-nedschorus-999999-issue-view-not-found.json",
}


def link_route(state, endpoint="repos/nedsnodes/nedsnodes/issues/1154"):
    capture = captured(LINK_STATES[state])
    record = capture_record_entry(capture.name)
    return {f"link {endpoint}": {"stdout_file": str(capture), "exit": record["exit_code"],
                                 "stderr": record["stderr"]}}


def description_with_lines_run(gate, lines, links):
    description = json.loads(captured("nedschorus-nedschorus-1363-pr-view-body.json").read_text())
    description["body"] += "\n\n" + "\n".join(lines)
    routes = base_routes()
    routes["body"] = {"stdout_file": str(scratch_file("-body.json", json.dumps(description)))}
    for link in links:
        routes.update(link)
    return run_gate(gate, BASE_PR, BASE_HEAD, routes)


def follow_up_passes(gate, lines, *links):
    run = description_with_lines_run(gate, lines, links)
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and sum(is_link_lookup(call) for call in run.calls) == len(links)), run.summary()


def follow_up_refusal_lines(line):
    return (f"GATE REFUSED (#{BASE_PR}): the description's line `{line}` has no `#follow_up` "
            "followed by a full https://github.com/ link.\n",
            "\nAdd `#follow_up <link>` to the end of that line.\n"
            "If the cause is known, link the open issue or pull request that fixes it.\n"
            "If the cause is not known, link an open issue that looks for it.\n"
            "If no such issue exists, open one with the /ghi-write skill, or link the outside "
            "project's issue when the cause is outside this repository.\n"
            "Editing the description is enough; no new commit is needed.\n"
            "Once the description has the link, run the gate again.\n")


def follow_up_refused(gate, refused_line, lines, *links):
    run = description_with_lines_run(gate, lines, links)
    return refused_with(run, BASE_PR, *follow_up_refusal_lines(refused_line)), run.summary()


def abandoned_link_refused(gate, line, link, route, what):
    run = description_with_lines_run(gate, [line], [route])
    return refused_with(
        run, BASE_PR,
        f"GATE REFUSED (#{BASE_PR}): the description's line `{line}` names after `#follow_up` "
        f"{link}, {what}\n",
        "\nReplace that link with an open issue or pull request that fixes the cause, or, if the "
        "cause is not known, an open issue that looks for it.\n"
        "If no such issue exists, open one with the /ghi-write skill",
        "Editing the description is enough; no new commit is needed.\n"
        "Once the description has the link, run the gate again.\n"), run.summary()


NOT_FIXED_WITH_FOLLOW_UP = f"Root cause not fixed: the harness drops the variable. #follow_up {FOLLOW_UP_LINK}"


def case_description_root_cause_not_fixed_line(gate):
    return follow_up_passes(gate, [NOT_FIXED_WITH_FOLLOW_UP], link_route("open issue"))


def case_follow_up_captured_not_fixed_line_without_it(gate):
    line = ("Root cause not fixed: PR #1299 changed what the notice is without updating the glossary "
            "entry that defines the notice; nothing ties a glossary definition to the code it describes.")
    run = description_run(gate, captured("nedschorus-nedschorus-1360-pr-view-body.json"))
    return refused_with(run, BASE_PR, *follow_up_refusal_lines(line)), run.summary()


def case_follow_up_missing_beside_a_root_cause_line(gate):
    line = ("Root cause not fixed: the test finds messages through a naming convention that nothing "
            "enforces. Those 19 constants belong to other hooks and owners, so this PR fixes only "
            "this hook's.")
    run = description_run(gate, captured("nedschorus-nedschorus-1298-pr-view-body.json"))
    return refused_with(run, BASE_PR, *follow_up_refusal_lines(line)), run.summary()


def case_follow_up_missing_on_an_outage_hashtag_line(gate):
    line = "#root_cause_not_fixed the outage had to end first; the cause is not yet known."
    return follow_up_refused(gate, line, [line])


def case_follow_up_link_to_a_commit(gate):
    line = ("#root_cause_not_fixed the harness drops the variable. #follow_up "
            "https://github.com/nedsnodes/nedsnodes/commit/40ad4f50c38e")
    return follow_up_refused(gate, line, [line])


def case_follow_up_link_without_the_hashtag(gate):
    line = f"#root_cause_not_fixed the harness drops the variable; see {FOLLOW_UP_LINK}"
    return follow_up_refused(gate, line, [line])


def case_follow_up_hashtag_with_a_markdown_citation(gate):
    return follow_up_passes(
        gate, ["#root_cause_not_fixed the harness drops the variable. #follow_up GHI "
               f"[Ask for the root cause at the moments a defect is fixed]({FOLLOW_UP_LINK})."],
        link_route("open issue"))


def case_follow_up_bare_link_ending_a_sentence(gate):
    return follow_up_passes(
        gate, [f"#root_cause_not_fixed the harness drops the variable. #follow_up {FOLLOW_UP_LINK}."],
        link_route("open issue"))


def case_follow_up_line_ending_in_carriage_return(gate):
    line = "#root_cause_not_fixed the outage had to end first."
    return follow_up_refused(gate, line, [line + "\r", "#root_cause the hook read a file it never checked."])


def case_follow_up_second_not_fixed_line_without_it(gate):
    line = "Root cause not fixed: a second cause stays."
    return follow_up_refused(gate, line, [NOT_FIXED_WITH_FOLLOW_UP, line], link_route("open issue"))


OPEN_FOLLOW_UP_ISSUES_HEADING = "OPEN FOLLOW-UP ISSUES: after the merge, add each issue below"


def follow_up_passes_without_open_issues(gate, lines, *links):
    run = description_with_lines_run(gate, lines, links)
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and sum(is_link_lookup(call) for call in run.calls) == len(links)
            and OPEN_FOLLOW_UP_ISSUES_HEADING not in run.stdout), run.summary()


def case_follow_up_link_states_that_pass(gate):
    numbers = {"issue closed as completed": 1585, "open pull request": 1636, "merged pull request": 1724}
    lines, links = [], []
    for state, number in numbers.items():
        kind = "pull" if "pull request" in state else "issues"
        lines.append(f"Root cause not fixed: cause {number} stays. #follow_up "
                     f"https://github.com/nedsnodes/nedsnodes/{kind}/{number}")
        links.append(link_route(state, f"repos/nedsnodes/nedsnodes/issues/{number}"))
    return follow_up_passes_without_open_issues(gate, lines, *links)


def case_follow_up_open_issue_printed_for_the_author(gate):
    run = description_with_lines_run(gate, [NOT_FIXED_WITH_FOLLOW_UP], [link_route("open issue")])
    heading_at = run.stdout.find(OPEN_FOLLOW_UP_ISSUES_HEADING)
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and heading_at > run.stdout.find("Run that command with GH_TOKEN") >= 0
            and run.stdout.endswith(f"\n  {FOLLOW_UP_LINK} from the line `{NOT_FIXED_WITH_FOLLOW_UP}`\n")), run.summary()


def case_follow_up_two_open_issues_printed_in_order_owner_in_capitals(gate):
    first_link = "https://github.com/Nedschorus/nedschorus/issues/1154"
    second_link = "https://github.com/nedsnodes/nedsnodes/issues/2078"
    first = f"#root_cause_not_fixed the harness drops the variable. #follow_up {first_link}"
    second = f"#root_cause_not_fixed a second cause stays. #follow_up {second_link}"
    run = description_with_lines_run(
        gate, [first, second],
        [link_route("open issue", "repos/Nedschorus/nedschorus/issues/1154"),
         link_route("open issue", "repos/nedsnodes/nedsnodes/issues/2078")])
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and run.stdout.endswith(f"\n  {first_link} from the line `{first}`\n"
                                    f"  {second_link} from the line `{second}`\n")), run.summary()


def case_follow_up_open_issue_in_another_repository_not_printed(gate):
    return follow_up_passes_without_open_issues(
        gate, ["#root_cause_not_fixed the harness drops the variable. #follow_up "
               "https://github.com/cli/cli/issues/1154"],
        link_route("open issue", "repos/cli/cli/issues/1154"))


def gate_copy_with_repository_names_module(gate, module_text):
    copy = gate_copy(gate.read_text())
    (copy.parent.parent / REPOSITORY_NAMES_COMMON).write_text(module_text)
    return copy


def case_repository_names_come_from_the_shared_module(gate):
    # Names the gate's own text does not hold, so only a gate that reads the module counts both as this repository.
    copy = gate_copy_with_repository_names_module(
        gate, 'REPOSITORY = "renamed-owner/renamed-repository"\nOLD_REPOSITORY = "earlier-owner/earlier-repository"\n')
    current_link = "https://github.com/renamed-owner/renamed-repository/issues/2078"
    old_link = "https://github.com/earlier-owner/earlier-repository/issues/1154"
    current = f"#root_cause_not_fixed a second cause stays. #follow_up {current_link}"
    old = f"#root_cause_not_fixed the harness drops the variable. #follow_up {old_link}"
    run = description_with_lines_run(
        copy, [current, old],
        [link_route("open issue", "repos/renamed-owner/renamed-repository/issues/2078"),
         link_route("open issue", "repos/earlier-owner/earlier-repository/issues/1154")])
    return (passed_pinned_to(run, BASE_PR, BASE_APPROVAL["commit_id"])
            and "--repo renamed-owner/renamed-repository --merge" in run.stdout
            and run.stdout.endswith(f"\n  {current_link} from the line `{current}`\n"
                                    f"  {old_link} from the line `{old}`\n")), run.summary()


def case_repository_names_module_failing_stops_the_gate(gate):
    copy = gate_copy_with_repository_names_module(gate, "raise SystemExit(3)\n")
    run = run_gate(copy, BASE_PR, BASE_HEAD, base_routes())
    return could_not_run_before_gh(
        run, "GATE COULD NOT RUN: could not read the repository's names, REPOSITORY and OLD_REPOSITORY, from ",
        "github_repository_name_and_name_before_project_rename__common.py; python3's error is just above this line.\n"
        "Fix the module or restore it from main, then run the gate again.\n"), run.summary()


def case_repository_names_module_printing_one_name_stops_the_gate(gate):
    copy = gate_copy_with_repository_names_module(
        gate, 'REPOSITORY = "nedsnodes/nedsnodes"\nOLD_REPOSITORY = ""\n')
    run = run_gate(copy, BASE_PR, BASE_HEAD, base_routes())
    return could_not_run_before_gh(
        run, "github_repository_name_and_name_before_project_rename__common.py: it printed "
        "`nedsnodes/nedsnodes `, not two names separated by a space.\n"
        "Fix the module or restore it from main, then run the gate again.\n"), run.summary()


def case_follow_up_issue_closed_as_not_planned(gate):
    return abandoned_link_refused(
        gate, NOT_FIXED_WITH_FOLLOW_UP, FOLLOW_UP_LINK, link_route("issue closed as not planned"),
        "an issue closed as not planned, so no work is planned on the cause the line leaves in place.")


def case_follow_up_pull_request_closed_unmerged(gate):
    link = "https://github.com/nedsnodes/nedsnodes/pull/1639"
    return abandoned_link_refused(
        gate, f"#root_cause_not_fixed the harness drops the variable. #follow_up {link}", link,
        link_route("pull request closed unmerged", "repos/nedsnodes/nedsnodes/issues/1639"),
        "a pull request closed without merging, so it will not fix the cause the line leaves in place.")


def case_follow_up_link_not_found(gate):
    line = ("#root_cause_not_fixed the harness drops the variable. #follow_up "
            "https://github.com/nedsnodes/nedsnodes/issues/999999")
    run = description_with_lines_run(
        gate, [line], [link_route("not found", "repos/nedsnodes/nedsnodes/issues/999999")])
    return could_not_run_after_gh(
        run, BASE_PR,
        "GATE COULD NOT RUN: could not read https://github.com/nedsnodes/nedsnodes/issues/999999, "
        f"which the description's line `{line}` names after `#follow_up`; any error gh printed is "
        "just above this line.\n",
        "\nIf gh's error says Not Found, the link names no issue or pull request the merge account "
        "can see: have the pull request's author correct the link in the description, then run "
        "the gate again.\nOtherwise run the gate again once; if it fails the same way, tell the "
        "user this message and gh's error.\n"), run.summary()


def case_follow_up_link_with_a_fragment(gate):
    return follow_up_passes(
        gate, [f"#root_cause_not_fixed the harness drops the variable. #follow_up {FOLLOW_UP_LINK}#issuecomment-1"],
        link_route("open issue"))


def case_follow_up_link_with_a_sub_path(gate):
    return follow_up_passes(
        gate, ["#root_cause_not_fixed the harness drops the variable. #follow_up "
               "https://github.com/nedsnodes/nedsnodes/pull/1636/files"],
        link_route("open pull request", "repos/nedsnodes/nedsnodes/issues/1636"))


def self_link_refused(gate, link, normalised_link, lookup_endpoint):
    line = f"#root_cause_not_fixed the harness drops the variable. #follow_up {link}"
    # The lookup is served, so a gate that looks the link up fails this case by not refusing,
    # not by making a call the gh stand-in was given no route for.
    run = description_with_lines_run(gate, [line], [link_route("open pull request", lookup_endpoint)])
    return (refused_with(
        run, BASE_PR,
        f"GATE REFUSED (#{BASE_PR}): the description's line `{line}` names after `#follow_up` "
        f"{normalised_link}, which is this pull request; a pull request cannot be the follow-up for "
        "a cause it leaves in place.\n",
        "\nReplace that link with an open issue or pull request that fixes the cause, or, if the "
        "cause is not known, an open issue that looks for it.\n"
        "If no such issue exists, open one with the /ghi-write skill",
        "\nIf this pull request does remove the cause, replace the whole line with a \"#root_cause\" "
        "line that names the cause it removes, and link nothing.\n"
        "Editing the description is enough; no new commit is needed.\n"
        "Once the description has the link, run the gate again.\n")
            and not any(is_link_lookup(call) for call in run.calls)), run.summary()


def case_follow_up_link_to_this_pull_request(gate):
    link = f"https://github.com/nedsnodes/nedsnodes/pull/{BASE_PR}"
    return self_link_refused(gate, link + "/files", link, f"repos/nedsnodes/nedsnodes/issues/{BASE_PR}")


def case_follow_up_issue_form_link_to_this_pull_request_in_other_letter_case(gate):
    link = f"https://github.com/Nedschorus/nedschorus/issues/{BASE_PR}"
    return self_link_refused(gate, link, link, f"repos/Nedschorus/nedschorus/issues/{BASE_PR}")


def case_follow_up_pull_request_link_whose_number_is_an_issue(gate):
    link = "https://github.com/nedsnodes/nedsnodes/pull/1154"
    line = f"#root_cause_not_fixed the harness drops the variable. #follow_up {link}"
    run = description_with_lines_run(gate, [line], [link_route("open issue")])
    return refused_with(
        run, BASE_PR,
        f"GATE REFUSED (#{BASE_PR}): the description's line `{line}` names after `#follow_up` "
        f"{link}, a pull-request link, but 1154 in nedsnodes/nedsnodes is an issue, not a pull "
        "request.\n",
        "\nIf that issue is the follow-up, change the link to "
        "https://github.com/nedsnodes/nedsnodes/issues/1154.\n"
        "If you meant a pull request, link it as "
        "https://github.com/<owner>/<repository>/pull/<its number>.\n"
        "Editing the description is enough; no new commit is needed.\n"
        "Once the description has the link, run the gate again.\n"), run.summary()


def case_follow_up_lookup_unparsable(gate):
    route = {"link repos/nedsnodes/nedsnodes/issues/1154": {
        "stdout_file": str(captured("nedschorus-nedschorus-665-inline-channel-paginated.json"))}}
    run = description_with_lines_run(gate, [NOT_FIXED_WITH_FOLLOW_UP], [route])
    return could_not_run_after_gh(
        run, BASE_PR, f"GATE COULD NOT RUN: could not parse what GitHub returned for {FOLLOW_UP_LINK}\n",
        JQ_ERROR_ABOVE, f"\n{RERUN_ONCE_JQ}\n"), run.summary()


APPROVAL_FIELD_FILTERS = (".commit_id", ".id", ".submitted_at", ".user.login")


def case_approval_field_read_fails(gate):
    # jq can read the approval, so only a failing jq makes these reads fail; read
    # unchecked, an empty .user.login let the gate pass naming no approver.
    details = []
    for field_filter in APPROVAL_FIELD_FILTERS:
        run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                       jq_failing_filter=field_filter)
        if not could_not_run_after_gh(run, BASE_PR, "GATE COULD NOT RUN: could not parse the approving review\n",
                                      JQ_ERROR_ABOVE, f"\n{RERUN_ONCE_JQ}\n"):
            details.append(f"{field_filter}: {run.summary()}")
    return not details, "; ".join(details)


NOT_FIXED_LINE_FILTERS = ("length", ".[0].line", ".[0].link // empty")


def case_not_fixed_line_read_fails(gate):
    # Read unchecked, an empty count skipped the loop, so a not-fixed line without
    # #follow_up passed.
    details = []
    for line_filter in NOT_FIXED_LINE_FILTERS:
        description = json.loads(captured("nedschorus-nedschorus-1363-pr-view-body.json").read_text())
        description["body"] += "\n\nRoot cause not fixed: a cause stays."
        routes = base_routes()
        routes["body"] = {"stdout_file": str(scratch_file("-body.json", json.dumps(description)))}
        run = run_gate(gate, BASE_PR, BASE_HEAD, routes,
                       jq_failing_filter=line_filter)
        if not could_not_run_after_gh(run, BASE_PR, f"GATE COULD NOT RUN: could not parse pull request {BASE_PR}'s description\n",
                                      JQ_ERROR_ABOVE, f"\n{RERUN_ONCE_JQ}\n"):
            details.append(f"{line_filter}: {run.summary()}")
    return not details, "; ".join(details)


def case_description_label_after_an_indented_bullet(gate):
    return description_passes(gate, captured("nedschorus-nedschorus-1278-pr-view-body.json"))


def case_description_label_in_bold_type(gate):
    return description_passes(gate, captured("nedschorus-nedschorus-1320-pr-view-body.json"))


def case_description_with_two_labelled_lines(gate):
    return follow_up_passes(
        gate, ["Root cause: the hook read a file it never checked exists.", NOT_FIXED_WITH_FOLLOW_UP],
        link_route("open issue"))


def unlabelled_description_with_line(line):
    description = json.loads(captured("nedschorus-nedschorus-1363-pr-view-body.json").read_text())
    description["body"] += "\n\n" + line
    return scratch_file("-body.json", json.dumps(description))


def case_description_no_defect_fixed_line(gate):
    return description_passes(gate, unlabelled_description_with_line("No defect fixed."))


def case_description_root_cause_without_its_colon(gate):
    return description_refused(
        gate, unlabelled_description_with_line("Root cause the hook read a file it never checked exists."))


def case_description_no_defect_fixed_without_its_period(gate):
    return description_refused(gate, unlabelled_description_with_line("No defect fixed"))


def case_description_root_cause_hashtag_line(gate):
    return description_passes(
        gate, unlabelled_description_with_line("#root_cause the hook read a file it never checked exists."))


def case_description_root_cause_not_fixed_hashtag_line(gate):
    return follow_up_passes(
        gate, [f"#root_cause_not_fixed the harness drops the variable. #follow_up {FOLLOW_UP_LINK}"],
        link_route("open issue"))


def case_description_no_defect_fixed_hashtag_line(gate):
    return description_passes(gate, unlabelled_description_with_line("#no_defect_fixed"))


def case_description_hashtag_in_bold_after_a_bullet(gate):
    return description_passes(
        gate, unlabelled_description_with_line("- **#root_cause** the hook read a file it never checked."))


def case_description_hashtag_run_on_into_a_longer_word(gate):
    return description_refused(
        gate, unlabelled_description_with_line("#root_causes the hook read a file it never checked."))


def case_description_hashtag_only_mid_line(gate):
    return description_refused(
        gate, unlabelled_description_with_line("This pull request has no #root_cause line."))


def case_description_without_a_label(gate):
    return description_refused(gate, captured("nedschorus-nedschorus-1363-pr-view-body.json"))


def case_description_with_the_label_only_mid_line(gate):
    return description_refused(gate, captured("nedschorus-nedschorus-1279-pr-view-body.json"))


def case_description_read_fails(gate):
    not_found = captured("nedschorus-nedschorus-999999-pr-view-body-not-found.json")
    record = capture_record_entry(not_found.name)
    run = description_run(gate, not_found, exit=record["exit_code"], stderr=record["stderr"])
    return (record["exit_code"] != 0
            and could_not_run_after_gh(
                run, BASE_PR,
                f"GATE COULD NOT RUN: could not read pull request {BASE_PR}'s description; any "
                "error gh printed is just above this line.\n", f"\n{RERUN_ONCE_GH}\n")), run.summary()


def case_description_reader_fails(gate):
    run = run_gate(gate, BASE_PR, BASE_HEAD, base_routes(),
                   description_reader_fails=True)
    reader = gate.parent / DESCRIPTION_DEFECT_LINE_READER.name
    return (could_not_run_after_gh(
        run, BASE_PR,
        f"GATE COULD NOT RUN: python3 {reader} exited nonzero when the gate ran it with pull request {BASE_PR}'s "
        "description on standard input, so the gate cannot read the description's defect lines; any error "
        "python3 or that program printed is just above this line.\n"
        "If that error says No such file or directory, that program is missing from the checkout the gate "
        "ran from.\n"
        "Otherwise that program or python3 cannot run, or that program has a defect, which the text of this "
        "description may set off; the cause is not the description's encoding, because GitHub gives the gate "
        "descriptions as UTF-8 text.\n"
        "Either way a rerun fails the same way: do not run the gate again, and do not repair the checkout, "
        "that program or python3 yourself.\n"
        "Tell the user every line the gate printed, the error above included, leave pull request "
        f"https://github.com/nedsnodes/nedsnodes/pull/{BASE_PR} unmerged, go on with other pull requests "
        "meanwhile, and run the gate on this one again only once the user says the cause is fixed.\n")
            and "not UTF-8" not in run.stderr), run.summary()



def case_description_unparsable(gate):
    # gh pr view exits 0 but prints what jq cannot read as a description: a
    # captured channel, a list, which has no body field.
    run = description_run(gate, captured("nedschorus-nedschorus-665-inline-channel-paginated.json"))
    return could_not_run_after_gh(
        run, BASE_PR, f"GATE COULD NOT RUN: could not parse pull request {BASE_PR}'s description\n",
        JQ_ERROR_ABOVE, f"\n{RERUN_ONCE_JQ}\n"), run.summary()


# THE VERDICT REVIEW MARKS CASES. The gate refuses when ned-review-merge's latest
# review whose state is APPROVED or CHANGES_REQUESTED lacks the marks
# scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py writes. In the captures,
# approval 5950181743 was typed by hand, as was request for changes 5949985134, whose capture
# of no inline comments stands in for a hand-typed request's; 5952986576 was posted by that
# program, with four comments opening "**Blocks**". Case A1 is the pass with no such review,
# B6 the pass of a posted request for changes.
PR_3881_REVIEWS = "nedsnodes-nedsnodes-3881-reviews-channel-paginated.json"


def pr_3881_routes(head=None):
    approval = review(PR_3881_REVIEWS, 5950181743)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-667-pr-view-state.json",
        headRefOid=head or approval["commit_id"], mergeStateStatus=CLEAN))}}
    routes.update(captured_channel_routes("reviews", "nedsnodes-nedsnodes-3881-reviews-channel"))
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    return approval, routes


def case_marks_hand_typed_approval_refused(gate):
    approval, routes = pr_3881_routes()
    run = run_gate(gate, "3881", approval["commit_id"], routes)
    return refused_with(
        run, "3881",
        "GATE REFUSED (#3881): ned-review-merge's latest review with a verdict, "
        "https://github.com/nedsnodes/nedsnodes/pull/3881#pullrequestreview-5950181743 (APPROVED), lacks the "
        "marks scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py writes: its body does not "
        "open with the line APPROVE.\n",
        "\nIt was posted some other way, such as by hand with gh pr review, so "
        "scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py cannot read its "
        "non-blocking findings to send the author after the merge.\n",
        "\nPost it with: python3 scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py "
        f"--pull-request 3881 --head-commit {approval['commit_id']} --github-account ned-review-merge <review file>\n",
        "\nGive each inline comment the finding_category merge-lane-2 judges it to have, fix-now or fix-later, or "
        "\"dropped\": true in its place for a finding merge-lane-2 drops: fix-now only for a finding that blocks the "
        "merge, since the posting program posts a review with a fix-now comment as a request for changes and refuses "
        "an approval that has one. A comment posted by hand carries no category on GitHub, so decide each one; keep "
        "the verdict that review gave.\n",
        "\nLeave the unmarked review at https://github.com/nedsnodes/nedsnodes/pull/3881#pullrequestreview-5950181743 "
        "on GitHub as it is: the gate reads only ned-review-merge's latest review with a verdict, which the review "
        "you post becomes.\n",
        f"\nThen run the gate again: scripts/merge-gate.sh 3881 {approval['commit_id']}\n"), run.summary()


# A commit pushed after the hand-typed approval: the approval covers an older commit than the head.
LATER_HEAD = "b" * 40


def case_marks_hand_typed_approval_of_older_commit_asks_for_review_of_head(gate):
    approval, routes = pr_3881_routes(head=LATER_HEAD)
    run = run_gate(gate, "3881", LATER_HEAD, routes)
    passed = refused_with(
        run, "3881",
        "https://github.com/nedsnodes/nedsnodes/pull/3881#pullrequestreview-5950181743 (APPROVED), lacks the marks",
        f"\nThat review covers {approval['commit_id']}, and the nn-head-commit is now {LATER_HEAD}, so do not post "
        f"its verdict again: a review posted now is recorded on {LATER_HEAD}, which no one has reviewed.\n",
        f"\nmerge-lane-2 commissions a new review of {LATER_HEAD} itself, as its seat-brief says for every pull "
        "request, starting with: scripts/pull-request-review-plan.py --pull-request 3881\n",
        "\nWhen that review is done, write merge-lane-2's verdict, body and the reviewers' findings into a review file",
        "\nLeave the unmarked review on GitHub as it is: the review of " + LATER_HEAD + " that you post becomes the one "
        "the gate reads.\n",
        "\nPost it with: python3 scripts/merge-lane-pull-request-reviewer-review-post-and-read-back.py --pull-request 3881 "
        f"--head-commit {LATER_HEAD} --github-account ned-review-merge <review file>\n",
        "\nWhen that review requests changes, the author's fix-round comes next, so do not run the gate until a later "
        "review approves.\n",
        f"\nWhen it approves, run the gate again: scripts/merge-gate.sh 3881 {LATER_HEAD}\n")
    return passed and f"--head-commit {approval['commit_id']}" not in run.stdout + run.stderr, run.summary()


def pr_636_request_routes(changed_fields, comments_routes):
    pin = review(PR_636_REVIEWS, 5285938045)
    routes = {"state": {"stdout_file": str(arranged_state(
        "nedschorus-nedschorus-636-pr-view-state.json",
        headRefOid=pin["commit_id"], mergeStateStatus=CLEAN))}}
    routes.update(channel_routes("reviews", channel_prefix(PR_636_REVIEWS, pin["id"], changed_fields)))
    routes.update(comments_routes)
    routes.update(QUIET_INLINE)
    routes.update(QUIET_ISSUE)
    return pin, routes


def case_marks_hand_typed_request_for_changes_refused(gate):
    pin, routes = pr_636_request_routes(None, review_comments_routes(HAND_TYPED_REQUEST_COMMENTS))
    run = run_gate(gate, "636", pin["commit_id"], routes)
    return refused_with(
        run, "636", "#pullrequestreview-5285920906 (CHANGES_REQUESTED), lacks the marks",
        "its body does not open with the line REQUEST_CHANGES, a blank line and the line **Blocking: N**.\n",
        "scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py "
        "cannot read its blocking findings to brief the author's fix-round.\n"), \
        run.summary()


def case_marks_request_for_changes_with_fewer_blocks_than_its_count_refused(gate):
    comments = channel_items(captured(POSTED_REQUEST_COMMENTS))
    blocks = [comment for comment in comments if comment["body"].lstrip().startswith("**Blocks")]
    fewer = scratch_file("-comments.json", json.dumps([comment for comment in comments if comment is not blocks[0]]))
    pin, routes = pr_636_request_routes(as_posted(PR_636_REVIEWS, 5285938045),
                                        channel_routes("review-comments", fewer))
    run = run_gate(gate, "636", pin["commit_id"], routes)
    return refused_with(
        run, "636", f"its body states **Blocking: {len(blocks)}**, but {len(blocks) - 1} of its comments "
        "open with **Blocks**.\n"), run.summary()


def case_marks_review_comments_read_fails(gate):
    pin, routes = pr_636_request_routes(
        as_posted(PR_636_REVIEWS, 5285938045),
        {"review-comments:paginated": {"stdout_file": str(scratch_file("-empty.json", "")),
                                       "stderr": "gh: Server Error (HTTP 502)\n", "exit": 1}})
    run = run_gate(gate, "636", pin["commit_id"], routes)
    return could_not_run_after_gh(
        run, "636", "GATE COULD NOT RUN: could not read the inline comments of review 5285920906 on pull request "
        "636; any error gh printed is just above this line.\n", f"\n{RERUN_ONCE_GH}\n"), run.summary()


def case_marks_check_program_fails(gate):
    approval, routes = pr_3881_routes()
    run = run_gate(gate, "3881", approval["commit_id"], routes, marks_check_fails=True)
    check_program = gate.parent / VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH.name
    return could_not_run_after_gh(
        run, "3881", f"GATE COULD NOT RUN: python3 {check_program} exited 5 when the gate gave it review 5950181743",
        "\nDo not run the gate again, do not merge pull request 3881 another way, and do not repair that program "
        "or python3 yourself.\n",
        "\nSend this whole message, with the error printed above it, to the agent-seat reboot-test, which owns that "
        "program, with SendMessage; run the gate again when reboot-test says the program is fixed.\n"), run.summary()


CASES = [
    ("A1 everything in order passes, pinned to the approval's commit", case_a1_pass_control),
    ("COUNT the new-activity count mode prints 0 on quiet channels and reads no state", case_new_activity_count_quiet),
    ("COUNT the new-activity count mode prints the number the gate's refusal names",
     case_new_activity_count_matches_the_gates_refusal),
    ("COUNT with no pin and no merge-account review, every comment counts",
     case_new_activity_count_without_a_pin_counts_everything),
    ("COUNT a pull request argument that is not a number could not run, exit 2, no gh call",
     case_new_activity_count_not_a_number),
    ("COUNT an unreadable review channel could not run, exit 2", case_new_activity_count_reviews_unreadable),
    ("NO-SANDBOX a failed run on main is noticed on stderr, and the gate still passes",
     case_no_sandbox_notice_for_a_failed_run_and_the_gate_still_passes),
    ("NO-SANDBOX the notice leaves a refusal a refusal, exit 1",
     case_no_sandbox_notice_leaves_a_refusal_a_refusal),
    ("NO-SANDBOX a stopped run is noticed with its reason",
     case_no_sandbox_notice_for_a_stopped_run),
    ("NO-SANDBOX an unreadable state file is noticed",
     case_no_sandbox_notice_for_an_unreadable_state_file),
    ("NO-SANDBOX after a follow-up request the notice is one line",
     case_no_sandbox_notice_shrinks_to_one_line_after_the_follow_up),
    ("NO-SANDBOX nothing is printed after a passing run, or without a state file",
     case_no_sandbox_notice_absent_after_a_passing_run_or_without_a_state_file),
    ("NO-SANDBOX a notice program that fails is said, and the gate goes on",
     case_no_sandbox_notice_program_failing_is_said_and_the_gate_goes_on),
    ("FAILED SUITES a recorded suite is shown as a notice, and the gate still passes",
     case_failed_suites_notice_and_the_gate_still_passes),
    ("FAILED SUITES nothing is printed without a record",
     case_failed_suites_notice_absent_without_a_record),
    ("FAILED SUITES an unreadable record is said, and the gate goes on",
     case_failed_suites_record_unreadable_is_said_and_the_gate_goes_on),
    ("LIVE CHAIN: PR 665 as the chain gates it, approved only by ned-review-merge, passes",
     case_live_chain_merge_account_only_approval),
    ("LIVE CHAIN: PR 667 as the chain gates it, since = ned-review-merge's later approval, passes",
     case_live_chain_second_approval_by_merge_account),
    ("LIVE CHAIN: PR 687, opened by the merge account, since = its COMMENTED review after "
     "mac-claude's approval, passes", case_live_chain_merge_account_opened_the_pull_request),
    ("LANE: PR 662, whose pin is the merge account's own approval, passes, the pin not counted",
     case_lane_662_merge_accounts_own_approval_is_not_new_activity),
    ("LANE: PR 5284, another account's approval with an inline comment at its own second and no "
     "merge-account review, passes", case_lane_5284_another_accounts_approval_with_an_inline_comment_at_its_own_second),
    ("LANE: PR 722 as merge-lane-2 gated it, the merge account's inline comments stamped a second "
     "after its review, passes", case_lane_722_merge_accounts_inline_comments_stamped_a_second_later),
    ("pytorch 114309's pin by another account, its inline comments stamped a second after it, passes",
     case_pytorch_114309_pins_inline_comments_stamped_a_second_later),
    ("F6 the pin's inline comment edited after reviewed-since is new activity",
     case_f6_pins_inline_comment_edited_after_since),
    ("an inline comment of another account's review at reviewed-since keeps its own time",
     case_pytorch_114309_another_accounts_review_keeps_its_comments_time),
    ("B1 an inline comment beyond the first page of 30 is counted", case_b1_inline_beyond_first_page),
    ("B1 an issue comment beyond the first page of 30 is counted", case_b1_issue_beyond_first_page),
    ("B1 a review beyond the first page of 30, by another account after the pin, is counted",
     case_b1_reviews_beyond_first_page),
    ("B2 the approval at the head, beyond the first page, is the pin", case_b2_pin_beyond_first_page),
    ("B6 the merge account's posted CHANGES_REQUESTED before a later approval passes",
     case_b6_merge_accounts_posted_request_for_changes_before_a_later_approval),
    ("C1 a missing token file could not run, before gh", case_c1_token_file_missing),
    ("C2 an empty token file could not run, before gh", case_c2_token_file_empty),
    ("D0 a third argument, a reviewed-since time, could not run, naming the count and the new form",
     case_d0_wrong_argument_count),
    ("D1 jq absent could not run, naming jq", case_d1_jq_absent),
    ("D1 gh absent could not run, naming gh", case_d1_gh_absent),
    ("D2 an abbreviated expected sha could not run, naming its length", case_d2_abbreviated_expected),
    ("D3 an expected sha that is not lowercase hex could not run", case_d3_expected_not_hex),
    ("E1 no approving review refuses", case_e1_no_approval),
    ("E2 a moved head refuses, naming both shas", case_e2_head_moved),
    ("E3 an approval of another commit refuses, naming both", case_e3_approval_covers_another_commit),
    ("E4 a draft refuses", case_e4_draft),
    ("E5 reviewDecision CHANGES_REQUESTED refuses", case_e5_review_decision_not_approved),
    ("E5 a request for changes posted between the gate's reads refuses: the state is read after the review channel",
     case_state_read_after_a_request_for_changes_posted_once_the_gate_began_refuses),
    ("E5 reviewDecision REVIEW_REQUIRED refuses", case_e5_review_decision_review_required),
    ("E5 a body-only COMMENTED review posted between the gate's review read and its state read refuses",
     case_body_only_commented_review_posted_between_the_reads_refuses),
    ("E5 a request for changes posted between the gate's reads that the state does not show yet refuses",
     case_request_for_changes_posted_between_the_reads_without_a_decision_change_refuses),
    ("E5 the merge account's draft review started between the gate's reads does not refuse a ready pull request",
     case_merge_account_draft_review_started_between_the_reads_passes),
    ("E5 the merge account's draft review open in both of the gate's reads does not refuse a ready pull request",
     case_merge_account_draft_review_open_in_both_reads_passes),
    ("E8 a review page jq cannot filter, followed by one it can, could not run",
     case_review_channel_page_jq_cannot_filter_followed_by_one_it_can_could_not_run),
    ("E8 the review channel's filter failing could not run", case_review_channel_filter_failing_could_not_run),
    ("E8 the comparison of the two review reads failing could not run, and claims no review changed",
     case_review_reads_comparison_failing_could_not_run),
    ("E6 mergeStateStatus DIRTY refuses", case_e6_dirty),
    ("E6 mergeStateStatus BLOCKED refuses", case_e6_blocked),
    ("E6 mergeStateStatus UNKNOWN, as a merged pull request reads, refuses", case_e6_unknown_as_captured),
    ("E7 inline comments after the approval refuse", case_e7_new_inline_comments),
    ("E10 a comment stamped exactly reviewed-since is not new", case_e10_stamped_exactly_since_is_not_new),
    ("E8 a pull request state jq cannot read could not run", case_e8_state_unparsable),
    ("E8 an approving review jq cannot read could not run", case_approval_field_read_fails),
    ("E9 gh failing on the pull request state read could not run", case_e9_state_read_fails),
    ("E9 gh failing on a channel read could not run", case_e9_gh_fails),
    ("E9 the inline comment channel failing after its first page could not run",
     case_e9_inline_channel_fails_after_its_first_page),
    ("E9 the issue comment channel failing after its first page could not run",
     case_e9_issue_channel_fails_after_its_first_page),
    ("RERUN every read that fails once with HTTP 502 or 504 is run once more, and the first try's output is not in the "
     "result", case_every_read_failing_once_with_a_gateway_error_is_run_once_more),
    ("RERUN a read that fails twice with HTTP 504 could not run, with gh's error",
     case_a_read_failing_twice_with_a_gateway_error_could_not_run),
    ("RERUN a read that fails with HTTP 401 is not run again", case_a_read_failing_with_another_error_is_not_run_again),
    ("F-a the chain's gate line exits 0 on a pass", case_fa_chain_line_passes_a_pass),
    ("F-a the chain's gate line stops on a refusal", case_fa_chain_line_stops_on_a_refusal),
    ("F-a the chain's gate line stops when the gate could not run",
     case_fa_chain_line_stops_when_the_gate_could_not_run),
    ("G1 a description with a \"Root cause not fixed:\" line passes",
     case_description_root_cause_not_fixed_line),
    ("G1 a description whose label follows an indented bullet passes",
     case_description_label_after_an_indented_bullet),
    ("G1 a description whose label is in bold type passes", case_description_label_in_bold_type),
    ("G1 a description with a root-cause line and a not-fixed line with #follow_up passes", case_description_with_two_labelled_lines),
    ("G1 a description with a \"No defect fixed.\" line passes", case_description_no_defect_fixed_line),
    ("G1 a description with a \"#root_cause\" line passes", case_description_root_cause_hashtag_line),
    ("G1 a description with a \"#root_cause_not_fixed\" line passes",
     case_description_root_cause_not_fixed_hashtag_line),
    ("G1 a description with a \"#no_defect_fixed\" line passes",
     case_description_no_defect_fixed_hashtag_line),
    ("G1 a description whose hashtag is in bold type after a bullet passes",
     case_description_hashtag_in_bold_after_a_bullet),
    ("G2 a description with no labelled line refuses", case_description_without_a_label),
    ("G2 a description whose hashtag runs on into a longer word refuses",
     case_description_hashtag_run_on_into_a_longer_word),
    ("G2 a description with \"#root_cause\" only in the middle of lines refuses",
     case_description_hashtag_only_mid_line),
    ("G2 a description with \"Root cause:\" only in the middle of lines refuses",
     case_description_with_the_label_only_mid_line),
    ("G2 a description with \"Root cause\" but no colon refuses",
     case_description_root_cause_without_its_colon),
    ("G2 a description with \"No defect fixed\" but no period refuses",
     case_description_no_defect_fixed_without_its_period),
    ("G3 gh failing on the description read could not run", case_description_read_fails),
    ("G3 a description jq cannot read could not run", case_description_unparsable),
    ("G3 the description reader failing could not run", case_description_reader_fails),
    ("MARKS a hand-typed approval by the merge account refuses", case_marks_hand_typed_approval_refused),
    ("MARKS a hand-typed approval of an older commit than the head asks for a review of the head",
     case_marks_hand_typed_approval_of_older_commit_asks_for_review_of_head),
    ("MARKS a hand-typed request for changes by the merge account refuses",
     case_marks_hand_typed_request_for_changes_refused),
    ("MARKS a request for changes with fewer Blocks comments than its count refuses",
     case_marks_request_for_changes_with_fewer_blocks_than_its_count_refused),
    ("MARKS gh failing on the review's comments could not run", case_marks_review_comments_read_fails),
    ("MARKS the marks check failing could not run", case_marks_check_program_fails),
    ("G3 the gate run from a directory other than its own finds the description reader",
     case_gate_run_from_another_directory_finds_its_reader),
    ("G4 the suite itself opens every fixture the gh stand-in serves, so the runner records it",
     case_every_served_fixture_is_opened_by_the_suite_itself),
    ("H1 a not-fixed hashtag line whose #follow_up link is a Markdown citation passes",
     case_follow_up_hashtag_with_a_markdown_citation),
    ("H1 a #follow_up link that ends a sentence passes", case_follow_up_bare_link_ending_a_sentence),
    ("H1 links to an issue closed as completed, an open pull request and a merged one pass",
     case_follow_up_link_states_that_pass),
    ("H8 a #follow_up link to an open issue in this repository is printed after the merge command",
     case_follow_up_open_issue_printed_for_the_author),
    ("H8 two open issues, one linked with its owner in capitals, are both printed in order",
     case_follow_up_two_open_issues_printed_in_order_owner_in_capitals),
    ("H8 a #follow_up link to an open issue in another repository passes and is not printed",
     case_follow_up_open_issue_in_another_repository_not_printed),
    ("NAMES links under both names the repository-names module holds count as this repository, and the merge command names the current one",
     case_repository_names_come_from_the_shared_module),
    ("NAMES a repository-names module that fails could not run, exit 2, no gh call",
     case_repository_names_module_failing_stops_the_gate),
    ("NAMES a repository-names module that prints one name could not run, exit 2, no gh call",
     case_repository_names_module_printing_one_name_stops_the_gate),
    ("H2 captured PR 1360's not-fixed line without #follow_up refuses",
     case_follow_up_captured_not_fixed_line_without_it),
    ("H2 captured PR 1298's not-fixed line without #follow_up refuses beside its root-cause line",
     case_follow_up_missing_beside_a_root_cause_line),
    ("H2 an outage's not-fixed hashtag line without #follow_up refuses",
     case_follow_up_missing_on_an_outage_hashtag_line),
    ("H2 a #follow_up link to a commit refuses", case_follow_up_link_to_a_commit),
    ("H2 an issue link without #follow_up refuses", case_follow_up_link_without_the_hashtag),
    ("H2 a not-fixed line ending in a carriage return is quoted without it",
     case_follow_up_line_ending_in_carriage_return),
    ("H2 a second not-fixed line without #follow_up refuses after a first that has it",
     case_follow_up_second_not_fixed_line_without_it),
    ("H3 a #follow_up link to an issue closed as not planned refuses",
     case_follow_up_issue_closed_as_not_planned),
    ("H3 a #follow_up link to a pull request closed without merging refuses",
     case_follow_up_pull_request_closed_unmerged),
    ("H4 a #follow_up link GitHub does not find could not run", case_follow_up_link_not_found),
    ("H4 a link lookup jq cannot read could not run", case_follow_up_lookup_unparsable),
    ("H4 a not-fixed line jq cannot read could not run", case_not_fixed_line_read_fails),
    ("H5 a #follow_up link with a #fragment passes", case_follow_up_link_with_a_fragment),
    ("H5 a #follow_up link with a sub-path passes", case_follow_up_link_with_a_sub_path),
    ("H6 a #follow_up link to the pull request being merged refuses before any lookup",
     case_follow_up_link_to_this_pull_request),
    ("H6 an /issues/ link to the pull request being merged, owner in capitals, refuses",
     case_follow_up_issue_form_link_to_this_pull_request_in_other_letter_case),
    ("H7 a /pull/ #follow_up link whose number is an issue refuses",
     case_follow_up_pull_request_link_whose_number_is_an_issue),
]


def capture_record_entry(file_name):
    for entry in CAPTURE_RECORD["captures"]:
        if entry["file"] == file_name:
            return entry
    raise SystemExit(f"merge-gate-test: {file_name} has no entry in capture-record.json")


CAPTURE_RECORD = json.loads(captured("capture-record.json").read_text())


def check_every_fixture_has_a_capture_record():
    recorded = {entry["file"] for entry in CAPTURE_RECORD["captures"]
                if entry.get("stored", True)}
    stored = {path.name for path in FIXTURES.iterdir() if path.name != "capture-record.json"}
    check("every stored fixture has a capture record, and every record's file is stored",
          recorded == stored,
          f"stored without record {sorted(stored - recorded)}, "
          f"recorded but missing {sorted(recorded - stored)}")


# ---------------------------------------------------------------------------
# Mutations: (name, [(old, new)], [case functions that must go red]).
# ---------------------------------------------------------------------------

# The pre-repository form was `export GH_TOKEN=$(cat $TOKEN_FILE)`, whose status
# is export's; the mutation puts that shape back in place of the whole block.
TOKEN_BLOCK = (
    'token=$(cat "$TOKEN_FILE" 2>/dev/null)\n'
    '[ $? -eq 0 ] || cannot "could not read the merge account\'s token at $TOKEN_FILE" '
    '"$TOKEN_ONLY_MERGE_ACCOUNT" "$TOKEN_TELL_THE_USER"\n'
    '[ -n "$token" ] || cannot "the token file $TOKEN_FILE is empty" '
    '"$TOKEN_ONLY_MERGE_ACCOUNT" "$TOKEN_TELL_THE_USER"\n'
    'export GH_TOKEN="$token"\n')

MUTATIONS = [
    ("the repository's names written into the gate instead of read from the module",
     [('read -r REPO OLD_REPOSITORY extra_name <<<"$repository_names"',
       'REPO=nedsnodes/nedsnodes OLD_REPOSITORY=nedschorus/nedschorus extra_name=')],
     [case_repository_names_come_from_the_shared_module]),
    ("a failing repository-names module not stopping the gate",
     [('  || cannot "$REPOSITORY_NAMES_UNREADABLE; python3', '  || : "$REPOSITORY_NAMES_UNREADABLE; python3')],
     [case_repository_names_module_failing_stops_the_gate]),
    ("one name from the repository-names module accepted",
     [('[ -n "$OLD_REPOSITORY" ] && [ -z "$extra_name" ]', 'true')],
     [case_repository_names_module_printing_one_name_stops_the_gate]),
    ("reviewed-since worked out without the pin, so everything since the start of the pull request counts",
     [("'[$approved] + [.[][] | select(.user.login == $merge_account",
       "'[\"1970-01-01T00:00:00Z\"] + [.[][] | select(.user.login == $merge_account")],
     [case_new_activity_count_matches_the_gates_refusal,
      case_lane_5284_another_accounts_approval_with_an_inline_comment_at_its_own_second]),
    ("without the verdict review marks refusal",
     [('fail "$marks_refused"', ': "$marks_refused"')],
     [case_marks_hand_typed_approval_refused, case_marks_hand_typed_approval_of_older_commit_asks_for_review_of_head, case_marks_hand_typed_request_for_changes_refused,
      case_marks_request_for_changes_with_fewer_blocks_than_its_count_refused]),
    ("an older commit's verdict reposted on the head",
     [('if [ "$verdict_review_commit" = "$head" ]; then', 'if true; then')],
     [case_marks_hand_typed_approval_of_older_commit_asks_for_review_of_head]),
    ("a request for changes checked without its comments",
     [('if [ "$verdict_review_state" = "CHANGES_REQUESTED" ]; then', 'if false; then')],
     [case_b6_merge_accounts_posted_request_for_changes_before_a_later_approval,
      case_marks_review_comments_read_fails]),
    ("the marks check failing read as a refusal",
     [("    *) cannot \"python3 $VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH", "    *) fail \"python3 $VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH")],
     [case_marks_check_program_fails]),
    ("F1 without --paginate", [(" --paginate)", ")")],
     [case_b1_inline_beyond_first_page, case_b1_issue_beyond_first_page,
      case_b1_reviews_beyond_first_page, case_b2_pin_beyond_first_page]),
    ("without the pull request state's parse checks",
     [('<<<"$state")             || cannot', '<<<"$state")             || true'),
      ('<<<"$state") || cannot', '<<<"$state") || true'),
      ('<<<"$state")      || cannot', '<<<"$state")      || true'),
      ('<<<"$state")                || cannot', '<<<"$state")                || true')],
     [case_e8_state_unparsable]),
    ("the pull request state's read failure refused, not could-not-run",
     [('[ $? -eq 0 ] || cannot "could not read pull request $PR\'s state',
       '[ $? -eq 0 ] || fail "could not read pull request $PR\'s state')],
     [case_e9_state_read_fails]),
    ("without the gh check", [("command -v gh >/dev/null 2>&1 ||", "true ||")],
     [case_d1_gh_absent]),
    ("without the argument count check", [("[ $# -eq 2 ] ||", "true ||")],
     [case_d0_wrong_argument_count]),
    ("the review-decision lines dropped",
     [("  CHANGES_REQUESTED) fail", "  CHANGES_REQUESTED_DROPPED) fail"),
      ("  REVIEW_REQUIRED) fail", "  REVIEW_REQUIRED_DROPPED) fail")],
     [case_e5_review_decision_not_approved, case_e5_review_decision_review_required]),
    ("the merge-state lines dropped",
     [('  UNKNOWN) fail', '  UNKNOWN_DROPPED) fail'), ('  DIRTY) fail', '  DIRTY_DROPPED) fail'),
      ('  BLOCKED) fail', '  BLOCKED_DROPPED) fail')],
     [case_e6_unknown_as_captured, case_e6_dirty, case_e6_blocked]),
    ("without the pass's GH_TOKEN line",
     [('echo "Run that command with GH_TOKEN', ': "Run that command with GH_TOKEN')],
     [case_a1_pass_control]),
    ("F2 bounded by the pin alone, without the merge account's own latest review",
     [("'[$approved] + [.[][] | select(.user.login == $merge_account)",
       "'[$approved] + [.[][] | select(false)")],
     [case_live_chain_merge_account_opened_the_pull_request]),
    ("F2's bound extended by every account's reviews, not only the merge account's",
     [("'[$approved] + [.[][] | select(.user.login == $merge_account)",
       "'[$approved] + [.[][] | select(true)")],
     [case_b1_reviews_beyond_first_page]),
    ("the merge account's draft review kept in the review channel",
     [("""reviews_raw=$(jq -s -c '[.[][] | select(.state != "PENDING")]'""",
       """reviews_raw=$(jq -s -c '[.[][] | select(true)]'""")],
     [case_merge_account_draft_review_open_in_both_reads_passes,
      case_merge_account_draft_review_started_between_the_reads_passes]),
    ("the review count's boundary moved to at-or-after, so the pin counts as new activity",
     [("select((.submitted_at | fromdateiso8601) > ($since", "select((.submitted_at | fromdateiso8601) >= ($since")],
     [case_a1_pass_control, case_lane_662_merge_accounts_own_approval_is_not_new_activity]),
    *((f"`{read}` run only once", [(f"$(gh_read {read}", f"$(gh {read}")],
       [case_every_read_failing_once_with_a_gateway_error_is_run_once_more])
      for read in ('api "repos/$REPO/pulls/$PR/reviews" --paginate', 'api "repos/$REPO/pulls/$PR/comments"',
                   'api "repos/$REPO/issues/$PR/comments"', 'api "repos/$REPO/pulls/$PR/reviews/$verdict_review_id/comments"',
                   'api "repos/$link_repo/issues/$link_number"', 'pr view "$PR" --repo "$REPO" --json headRefOid',
                   'pr view "$PR" --repo "$REPO" --json body')),
    ("without the inline comment channel's read check",
     [('[ $? -eq 0 ] || cannot "could not read the inline comments',
       ': || cannot "could not read the inline comments')],
     [case_e9_inline_channel_fails_after_its_first_page]),
    ("without the issue comment channel's read check",
     [('[ $? -eq 0 ] || cannot "could not read the issue comments',
       ': || cannot "could not read the issue comments')],
     [case_e9_issue_channel_fails_after_its_first_page]),
    ("F4's merge-account filter re-added to the pin",
     [('select(.state == "APPROVED")',
       'select(.state == "APPROVED" and .user.login != "ned-review-merge")')],
     # 665 alone: with the filter back, 667 pins mac-claude's approval and the
     # merge account's own later approval is within F2's bound, so it passes.
     [case_live_chain_merge_account_only_approval]),
    ("F6 by created_at alone", [("[.created_at, .updated_at]", "[.created_at]")],
     [case_f6_pins_inline_comment_edited_after_since]),
    ("every inline comment read at its own latest timestamp, none at its review's",
     [("then $review_at else $latest end", "then $latest else $latest end")],
     [case_lane_722_merge_accounts_inline_comments_stamped_a_second_later,
      case_pytorch_114309_pins_inline_comments_stamped_a_second_later]),
    ("an inline comment edited after its review read at its review's time",
     [("$review_at != null and $latest <= $review_at + 1", "$review_at != null")],
     [case_f6_pins_inline_comment_edited_after_since]),
    ("every account's reviews' inline comments read at the review's time",
     [("select(.id == $approval_id or .user.login == $merge_account)", "select(true)")],
     [case_pytorch_114309_another_accounts_review_keeps_its_comments_time]),
    ("the boundary moved to at-or-after",
     [("\n                   > ($since | fromdateiso8601))]",
       "\n                   >= ($since | fromdateiso8601))]")],
     [case_e10_stamped_exactly_since_is_not_new]),
    ("the token read with export's status",
     [(TOKEN_BLOCK, 'export GH_TOKEN=$(cat "$TOKEN_FILE" 2>/dev/null)\n')],
     [case_c1_token_file_missing]),
    ("without the jq check", [("command -v jq >/dev/null 2>&1 ||", "true ||")],
     [case_d1_jq_absent]),
    ("without the expected-sha checks",
     [('*[!0-9a-f]*|"") cannot', '*[!0-9a-f]*|"") :'), ("[ ${#EXPECTED} -eq 40 ] ||", "true ||")],
     [case_d2_abbreviated_expected, case_d3_expected_not_hex]),
    ("without the head check", [('[ "$head" = "$EXPECTED" ] ||', "true ||")],
     [case_e2_head_moved]),
    ("without the pin-is-head check", [('[ "$approved_sha" = "$head" ] ||', "true ||")],
     [case_e3_approval_covers_another_commit]),
    ("without the description check", [('[ "$defect_lines" != "[]" ] ||', "true ||")],
     [case_description_without_a_label]),
    ("the description reader found from the working directory",
     [('DESCRIPTION_DEFECT_LINE_READER="$(dirname "${BASH_SOURCE[0]}")/', 'DESCRIPTION_DEFECT_LINE_READER="scripts/')],
     [case_gate_run_from_another_directory_finds_its_reader]),
    ("without the description reader's check",
     [('[ $? -eq 0 ] || cannot "python3 $DESCRIPTION_DEFECT_LINE_READER exited nonzero',
       'true || cannot "python3 $DESCRIPTION_DEFECT_LINE_READER exited nonzero')],
     [case_description_reader_fails]),
    ("no line read as a not-fixed line",
     [('select(.kind == "root_cause_not_fixed")', "select(false)")],
     [case_follow_up_captured_not_fixed_line_without_it]),
    ("without the #follow_up check", [('[ -n "$link" ] || fail', "true || fail")],
     [case_follow_up_captured_not_fixed_line_without_it, case_follow_up_link_to_a_commit]),
    ("only the first not-fixed line checked", [("line_index < not_fixed_count", "line_index < 1")],
     [case_follow_up_second_not_fixed_line_without_it]),
    ("an issue closed as not planned not refused",
     [("    issue-closed-not-planned) fail", "    issue-closed-not-planned-never) fail")],
     [case_follow_up_issue_closed_as_not_planned]),
    ("a pull request closed without merging not refused",
     [("    pull-request-closed-unmerged) fail", "    pull-request-closed-unmerged-never) fail")],
     [case_follow_up_pull_request_closed_unmerged]),
    ("without the link lookup check",
     [('[ $? -eq 0 ] || cannot "could not read $link', ': || cannot "could not read $link')],
     [case_follow_up_link_not_found]),
    ("without the link lookup parse check",
     [('[ $? -eq 0 ] || cannot "could not parse what GitHub returned', ': || cannot "could not parse what GitHub returned')],
     [case_follow_up_lookup_unparsable]),
    ("a link to the pull request being merged not refused",
     [('[ "$link_number" != "$PR" ] || fail', 'true || fail')],
     [case_follow_up_link_to_this_pull_request,
      case_follow_up_issue_form_link_to_this_pull_request_in_other_letter_case]),
    ("the link's owner and repository compared in their own letter case",
     [("lower=$(tr '[:upper:]' '[:lower:]' <<<\"$link_repo\")", 'lower=$link_repo')],
     [case_follow_up_issue_form_link_to_this_pull_request_in_other_letter_case]),
    ("an open issue read as live, so it is not printed",
     [('elif .state == "open" then "open-issue"', 'elif false then "open-issue"')],
     [case_follow_up_open_issue_printed_for_the_author]),
    ("an open issue printed whatever its repository",
     [('! link_is_this_repository || open_follow_up_issues',
       'false || open_follow_up_issues')],
     [case_follow_up_open_issue_in_another_repository_not_printed]),
    ("an open issue's repository compared in its own letter case",
     [("lower=$(tr '[:upper:]' '[:lower:]' <<<\"$link_repo\")", 'lower=$link_repo')],
     [case_follow_up_two_open_issues_printed_in_order_owner_in_capitals]),
    ("each open issue replacing the one before",
     [('|| open_follow_up_issues+=', '|| open_follow_up_issues=')],
     [case_follow_up_two_open_issues_printed_in_order_owner_in_capitals]),
    ("the open follow-up issues never printed",
     [('[ -z "$open_follow_up_issues" ] || printf', 'true || printf')],
     [case_follow_up_open_issue_printed_for_the_author]),
    ("the open follow-up issues' heading printed when there are none",
     [('[ -z "$open_follow_up_issues" ] || printf', 'false || printf')],
     [case_follow_up_link_states_that_pass]),
    ("a /pull/ link whose number is an issue read as live",
     [('then "issue-at-a-pull-request-link"', 'then "live"')],
     [case_follow_up_pull_request_link_whose_number_is_an_issue]),
    ("without the description read check",
     [('[ $? -eq 0 ] || cannot "could not read pull request $PR\'s description',
       ': || cannot "could not read pull request $PR\'s description')],
     [case_description_read_fails]),
    ("the review channel read page by page, so a bad page is skipped",
     [("""reviews_raw=$(jq -s -c '[.[][] | select(.state != "PENDING")]'""",
       """reviews_raw=$(jq -c '[.[] | select(.state != "PENDING")]'""")],
     [case_review_channel_page_jq_cannot_filter_followed_by_one_it_can_could_not_run]),
    ("without the review channel filter's check",
     [("""select(.state != "PENDING")]' <<<"$reviews_raw")\n[ $? -eq 0 ] || cannot""",
       """select(.state != "PENDING")]' <<<"$reviews_raw")\n: || cannot""")],
     [case_review_channel_filter_failing_could_not_run]),
    ("without the review reads comparison's check",
     [("""<<<"$reviews_raw_read_before_state"$'\\n'"$reviews_raw")\n[ $? -eq 0 ] || cannot""",
       """<<<"$reviews_raw_read_before_state"$'\\n'"$reviews_raw")\n: || cannot""")],
     [case_review_reads_comparison_failing_could_not_run]),
    ("without the approving review's parse checks",
     [('|| cannot "$APPROVAL_UNPARSABLE"', '|| : "$APPROVAL_UNPARSABLE"')],
     [case_approval_field_read_fails]),
    ("without the not-fixed lines' parse checks",
     [('|| cannot "$DESCRIPTION_UNPARSABLE"', '|| : "$DESCRIPTION_UNPARSABLE"')],
     [case_not_fixed_line_read_fails]),
    ("without the not-fixed count check",
     [('not_fixed_count=$(jq length <<<"$not_fixed")                    || cannot',
       'not_fixed_count=$(jq length <<<"$not_fixed")                    || true || cannot')],
     [case_not_fixed_line_read_fails]),
    ("without the no-sandbox notice",
     [('if ! python3 "$NO_SANDBOX_SUITES_PROGRAM" --print-merge-gate-notice-of-last-failed-or-stopped-run',
       'if false && python3 "$NO_SANDBOX_SUITES_PROGRAM" --print-merge-gate-notice-of-last-failed-or-stopped-run')],
     [case_no_sandbox_notice_for_a_failed_run_and_the_gate_still_passes]),
    ("the no-sandbox notice program's failure not said",
     [("--print-merge-gate-notice-of-last-failed-or-stopped-run failed; its error", "--print-merge-gate-notice-of-last-failed-or-stopped-run x; its error")],
     [case_no_sandbox_notice_program_failing_is_said_and_the_gate_goes_on]),
    ("without the failed suites notice",
     [('if ! python3 "$FAILED_SUITES_RECORD_PROGRAM" --print-merge-gate-notice >&2',
       'if false && python3 "$FAILED_SUITES_RECORD_PROGRAM" --print-merge-gate-notice >&2')],
     [case_failed_suites_notice_and_the_gate_still_passes]),
    ("the failed suites notice program's failure not said",
     [("--print-merge-gate-notice failed; its error", "--print-merge-gate-notice ended; its error")],
     [case_failed_suites_record_unreadable_is_said_and_the_gate_goes_on]),
    ("without the description parse check",
     [('<<<"$body_read")\n[ $? -eq 0 ] || cannot "$DESCRIPTION_UNPARSABLE"',
       '<<<"$body_read")\n: || cannot "$DESCRIPTION_UNPARSABLE"')],
     [case_description_unparsable]),
]


def case_name_of(function):
    for name, candidate in CASES:
        if candidate is function:
            return name
    raise SystemExit(f"merge-gate-test: mutation names an unlisted case {function.__name__}")


def run_mutations():
    source = GATE.read_text()
    for mutation_name, replacements, targets in MUTATIONS:
        mutated = source
        applied = True
        for old, new in replacements:
            if mutated.count(old) < 1:
                applied = False
                check(f"mutation '{mutation_name}' applied", False,
                      f"replacement text not found in merge-gate.sh: {old!r}")
                break
            mutated = mutated.replace(old, new)
        if not applied:
            continue
        mutated_gate = gate_copy(mutated)
        for target in targets:
            ok, detail = target(mutated_gate)
            check(f"mutation '{mutation_name}' turns red: {case_name_of(target)}", not ok,
                  f"the case still passed against the mutated gate: {detail}")


def open_file_descriptor_count():
    return len(os.listdir("/dev/fd"))


def run_cases(gate, label):
    passed = 0
    for name, function in CASES:
        ok, detail = function(gate)
        check(f"{label}{name}", ok, detail)
        passed += ok
    return passed


def check_stand_in_fails_when_it_cannot_send_or_log():
    """Without these exits, a case could pass on an empty response, an unlogged call or an
    unarranged call; each must also reach the failure log run_gate reads."""
    case_dir = Path(tempfile.mkdtemp(dir=scratch))
    stand_in = case_dir / "gh"
    stand_in.write_text(gh_stand_in({"body": {"stdout": "{}"}}, case_dir))
    stand_in.chmod(0o755)
    call_log = case_dir / "gh-calls"
    (case_dir / "route-0-stdout").unlink()
    for name, call_log_path, argv_tail, code, reason in (
            ("send a route's stdout", call_log, ["pr", "view", "1", "--json", "body"], 98, "could not send"),
            ("log a call", case_dir, ["pr", "view", "1", "--json", "body"], 96, "could not log"),
            ("find a route for a call", call_log, ["pr", "list"], 97, "unarranged gh call")):
        failure_log = case_dir / f"gh-stand-in-failures-{code}"
        result = subprocess.run([str(stand_in), *argv_tail], capture_output=True, text=True,
                                env={**os.environ, "MERGE_GATE_TEST_GH_CALL_LOG": str(call_log_path),
                                     "MERGE_GATE_TEST_GH_STAND_IN_FAILURE_LOG": str(failure_log)})
        logged = failure_log.read_text() if failure_log.exists() else ""
        check(f"the gh stand-in fails, in its failure log too, when it cannot {name}",
              result.returncode == code and reason in result.stderr and reason in logged,
              f"exit {result.returncode}, stderr {result.stderr.strip()!r}, failure log {logged!r}")


def check_run_gate_fails_a_run_whose_stand_in_failed():
    """With its inline route gone, the case that scripts an inline-channel failure still
    passes on the gate's exit 2, so run_gate itself must fail."""
    routes = {key: route for key, route in base_routes().items() if key != "inline:paginated"}
    failures_before = len(failures)
    # Its FAIL line is the expected outcome here, so it is kept off the suite's output.
    with contextlib.redirect_stdout(io.StringIO()):
        run_gate(GATE, BASE_PR, BASE_HEAD, routes)
    recorded = failures[failures_before:]
    del failures[failures_before:]
    check("run_gate records a failed check when the gh stand-in fails for a reason of its own",
          len(recorded) == 1 and recorded[0].startswith("the gh stand-in served every call"),
          f"failed checks recorded: {recorded!r}")


def check_gate_copy_opens_the_marks_check_by_its_checkout_path():
    """The gate runs the marks check through a link in the scratch directory, which the
    suite input recorder does not trace to the checkout; gate_copy must open it there."""
    opened, listening = [], [True]
    # An audit hook cannot be removed, so this one stops recording once the copy is made.
    sys.addaudithook(lambda event, arguments: listening[0] and event == "open"
                     and opened.append(str(arguments[0])))
    gate_copy("")
    listening[0] = False
    check("gate_copy opens the marks check by its checkout path",
          str(VERDICT_REVIEW_POSTING_PROGRAM_MARKS_CHECK_PROGRAM_PATH) in opened,
          f"opened {opened!r}")


def main():
    if BASH is None:
        raise SystemExit("merge-gate-test: bash is not on PATH")
    check_every_fixture_has_a_capture_record()
    check_stand_in_fails_when_it_cannot_send_or_log()
    check_run_gate_fails_a_run_whose_stand_in_failed()
    check("the CLEAN spelling came from a capture", CLEAN == "CLEAN", f"read {CLEAN!r}")
    check_gate_copy_opens_the_marks_check_by_its_checkout_path()
    open_before = open_file_descriptor_count()
    unmutated = run_cases(gate_copy(GATE.read_text()), "unmutated copy: ")
    run_mutations()
    # No ": " in the name: run-all-test-suites.py cuts a FAIL line's name at the first ": "
    # no other case shares, so a failure would be recorded under a name its pass never clears.
    real_gate_name = f"{case_name_of(case_a1_pass_control)}, on the real merge-gate.sh"
    check("the real merge-gate.sh case's name holds no \": \"", ": " not in real_gate_name,
          real_gate_name)
    real_gate_ok, real_gate_detail = case_a1_pass_control(GATE)
    check(real_gate_name, real_gate_ok, real_gate_detail)
    open_after = open_file_descriptor_count()
    check("no file descriptor is left open by the cases and mutations",
          open_after == open_before, f"{open_before} open before them, {open_after} after")
    print(f"\n{unmutated} of {len(CASES)} cases passed on the unmutated copy; case A1 "
          f"{'passed' if real_gate_ok else 'failed'} on the real merge-gate.sh")
    shutil.rmtree(scratch, ignore_errors=True)
    if failures:
        print(f"\n{len(failures)} check(s) failed:")
        for name in failures:
            print(f"  {name}")
        sys.exit(1)
    print("\nall cases passed")


if __name__ == "__main__":
    main()
