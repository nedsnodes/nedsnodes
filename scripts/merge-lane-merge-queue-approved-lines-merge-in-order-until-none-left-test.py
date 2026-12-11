#!/usr/bin/env python3
"""Tests for merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py.

Each case runs the program on a merge queue file in a temporary directory, with a fake gh
and a fake merge program that read and change one JSON state file, so no case reads or
writes GitHub, the live merge queue file or the merge-helpers directory. Given the merge
program's record file option and an outcome with "background", the fake merge program
starts its after-merge test run in a process of its own as the real one does, which ends
once the outcome's conditions hold, each a file that the batch or another fake writes, and
exits 5. The checks between merges are 0.02 seconds apart.
"""
import contextlib
import fcntl
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROGRAM = Path(__file__).resolve().with_name(
    "merge-lane-merge-queue-approved-lines-merge-in-order-until-none-left.py")
_spec = importlib.util.spec_from_file_location("merge_queue", PROGRAM)
program = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(program)
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

STOP_FILE_NAME = program.merge_program.MERGE_QUEUE_STOP_FILE_NAME
A = "a" * 40
B = "b" * 40
C = "c" * 40
MOVED = "d" * 40
QUEUED = "2026-11-25T10:00:00Z"

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
state_file = os.environ["FAKE_STATE"]
state = json.load(open(state_file))
argv = sys.argv[1:]
with open(state_file + ".gh-calls", "a") as log:
    log.write(json.dumps(argv) + "\n")
for garbled in state.get("gh_garbles", []):
    if " ".join(argv).startswith(garbled):
        print("<html>502</html>"); sys.exit(0)
for failing in state.get("gh_fails_once", []):
    marker = state_file + ".failed-once-" + failing.replace("/", "-")
    if " ".join(argv).startswith(failing) and not os.path.exists(marker):
        open(marker, "w").close()
        print("[cut"); sys.stderr.write("HTTP 504: 504 Gateway Timeout\n"); sys.exit(1)
for failing in state.get("gh_fails", []):
    if " ".join(argv).startswith(failing):
        sys.stderr.write("HTTP 502: bad gateway\n"); sys.exit(1)
for call, lines in state.get("gh_queue_appends", {}).items():
    marker = state_file + ".appended-on-" + call.replace(" ", "-").replace("/", "-")
    if " ".join(argv).startswith(call) and not os.path.exists(marker):
        open(marker, "w").close()
        with open(os.environ["FAKE_QUEUE"], "a") as queue:
            queue.writelines(line + "\n" for line in lines)
if argv[:2] == ["pr", "view"]:
    print(json.dumps(state["prs"][argv[2]]))
elif argv[:2] == ["pr", "list"] and "--label" in argv:
    print(json.dumps([{"number": n} for n in state.get("high_priority", [])]))
elif argv[:2] == ["pr", "list"]:
    branch = argv[argv.index("--head") + 1]
    print(json.dumps([{"number": n} for n in state.get("branches", {}).get(branch, [])]))
elif argv[0] == "api" and "/compare/main..." in argv[1]:
    head = argv[1].split("...")[-1]
    # As on GitHub: once merged with a merge commit, a head is its own merge base with main.
    if any(entry["headRefOid"] == head and entry["state"] == "MERGED"
           for entry in state["prs"].values()):
        print(head)
    elif head not in state.get("merge_bases", {}):
        sys.stderr.write("HTTP 404: no common ancestor\n"); sys.exit(1)
    else:
        print(state["merge_bases"][head])
elif argv[:2] == ["api", "graphql"]:
    import re
    numbers = re.findall(r"pullRequest\(number:([0-9]+)\)", argv[-1])
    print(json.dumps({"data": {"repository": {
        f"p{n}": {"headRefOid": state["prs"][n]["headRefOid"],
                  "files": {"nodes": [{"path": path} for path in state["changed_files"][n]]}}
        for n in numbers if n in state.get("changed_files", {})}}}))
else:
    sys.stderr.write(f"fake gh has no route for {argv}\n"); sys.exit(1)
'''

FAKE_MERGE_PROGRAM = r'''import fcntl, glob, json, os, sys, time
state_file = os.environ["FAKE_STATE"]
state = json.load(open(state_file))
number, head = sys.argv[1:3]
outputs = sys.argv[sys.argv.index("--merge-lane-worktrees-and-outputs-directory") + 1]
with open(state_file + ".merge-calls", "a") as log:
    log.write(json.dumps(sys.argv[1:sys.argv.index("--merge-lane-worktrees-and-outputs-directory")]) + "\n")
outcome = state["merge_outcomes"].get(number, {"exit": 0, "merged": True})
for line in outcome.get("queue_append", []):
    with open(os.environ["FAKE_QUEUE"], "a") as queue:
        queue.write(line + "\n")
if outcome.get("merged"):
    state["prs"][number].update(state="MERGED", mergeCommit={"oid": number.rjust(40, "e")})
    for other in outcome.get("retargets", []):
        state["prs"][other]["baseRefName"] = "main"
json.dump(state, open(state_file, "w"))
print(outcome.get("output", "SUMMARY: 1 suite passed"))


def runs_ended():
    return sorted(path.rsplit("-", 1)[-1] for path in glob.glob(state_file + ".run-ended-*"))


def wait_until(condition):
    deadline = time.time() + 30
    while not condition() and time.time() < deadline:
        time.sleep(0.02)


def record_written_whole(record_file, record):
    # As the real merge program writes it: a batch reading the record mid-write would see it
    # empty and stop as if the record were garbled.
    json.dump(record, open(record_file + ".tmp", "w"))
    os.replace(record_file + ".tmp", record_file)


record_option = "--after-merge-test-run-in-background-record-file"
with open(state_file + ".merge-call-details", "a") as log:
    log.write(json.dumps({"number": number, "in_background": record_option in sys.argv,
                          "runs_ended": runs_ended()}) + "\n")
background = outcome.get("background")
if background is not None and record_option in sys.argv:
    record_file = sys.argv[sys.argv.index(record_option) + 1]
    output_file = record_file[:-len(".json")] + ".out"
    output = open(output_file, "w")
    fcntl.flock(output, fcntl.LOCK_EX)
    process_id = os.fork()
    if process_id == 0:
        def record_whole():
            try:
                return json.load(open(record_file))
            except (OSError, ValueError):
                return None
        batches = os.path.join(os.path.dirname(state_file), "merge-queue-merge-batches")
        # The details line, not the merge-calls line, is written after the later merge's runs-ended
        # sample, so this run cannot end inside that sample's window.
        wait_until(lambda: len(open(state_file + ".merge-call-details").read().splitlines())
                   >= background.get("waits_for_merge_calls", 0)
                   and set(background.get("waits_for_runs_of", [])) <= set(runs_ended())
                   and all(os.path.exists(path) for path in background.get("waits_for_files", []))
                   and (not background.get("waits_for_a_stopped_notice") or glob.glob(
                       os.path.join(batches, "merge-batch-outcome-notices-for-merge-lane-2",
                                    "stopped-*"))))
        wait_until(lambda: record_whole() is not None or background.get("garbled_record"))
        in_progress = os.path.join(batches, "merge-batch-merge-in-progress.txt")
        open(f"{state_file}.in-progress-seen-by-run-{number}", "w").write(
            open(in_progress).read() if os.path.exists(in_progress) else "")
        if background.get("killed"):
            os.kill(os.getpid(), 9)
        output.write(background.get("output", "SUMMARY: 1 suite passed") + "\n")
        output.flush()
        if not background.get("garbled_record"):
            record_written_whole(record_file, {**record_whole(), "exit_code": background["exit"]})
        if background["exit"] in (3, 4):
            open(os.path.join(outputs, "merge-queue-stopped.txt"), "w").write(
                f"pull request {number}'s merge program exited {background['exit']}\n")
        open(f"{state_file}.run-ended-{number}", "w").close()
        os._exit(0)
    output.close()
    if background.get("garbled_record"):
        open(record_file, "w").write("not a record\n")
    else:
        record_written_whole(record_file, {"pull_request": int(number),
                                           "merge_commit": number.rjust(40, "e"),
                                           "process_id": process_id, "output_file": output_file})
    wait_until(lambda: set(outcome.get("merge_waits_for_runs_of", [])) <= set(runs_ended()))
    sys.exit(5)
if outcome["exit"] in (3, 4):
    open(os.path.join(outputs, "merge-queue-stopped.txt"), "a").write(
        f"pull request {number}'s merge program exited {outcome['exit']}\n")
sys.exit(outcome["exit"])
'''

FAKE_FOLLOW_UP = r'''import os, sys
if os.environ.get("FAKE_FOLLOW_UP_FAILS"):
    print("Traceback: no reviews"); sys.exit(1)
print(f"#follow_up_request pull request {sys.argv[1]}\n1. fix-later: something\nrun with: {' '.join(sys.argv[2:])}")
'''

failures = []


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}")
    if not condition:
        failures.append(name)
        for line in str(detail).splitlines()[:40]:
            print(f"      {line}")


def pr(head, base="main", state="OPEN"):
    return {"state": state, "headRefOid": head, "baseRefName": base, "mergeCommit": None}


class Case:
    def __init__(self, scratch, name, queue_lines, prs, merge_outcomes=None,
                 branches=None, gh_fails=None, gh_garbles=None, gh_queue_appends=None,
                 high_priority=(), prose_only_heads=None, merge_bases=None, gh_fails_once=(),
                 changed_files=None):
        self.directory = scratch / name
        self.directory.mkdir()
        self.queue = self.directory / "merge-queue.txt"
        self.queue.write_text("".join(line + "\n" for line in queue_lines))
        self.batches = self.directory / "merge-queue-merge-batches"
        self.outputs = self.directory / "merge-helpers"
        self.outputs.mkdir()
        self.state = self.directory / "state.json"
        self.state.write_text(json.dumps({
            "prs": prs, "merge_outcomes": merge_outcomes or {},
            "branches": branches or {}, "gh_fails": gh_fails or [],
            "gh_garbles": gh_garbles or [], "gh_queue_appends": gh_queue_appends or {},
            "high_priority": list(high_priority), "gh_fails_once": list(gh_fails_once),
            "changed_files": changed_files or {},
            "merge_bases": {**{head: "0" * 40 for head in prose_only_heads or ()},
                            **(merge_bases or {})}}))
        self.prose_only_heads = prose_only_heads
        bin_directory = self.directory / "bin"
        bin_directory.mkdir()
        self.gh = bin_directory / "gh"
        self.gh.write_text(FAKE_GH)
        self.gh.chmod(0o755)
        self.merge_program = bin_directory / "merge.py"
        self.merge_program.write_text(FAKE_MERGE_PROGRAM)
        self.follow_up = bin_directory / "follow-up.py"
        self.follow_up.write_text(FAKE_FOLLOW_UP)
        self.environment = {"FAKE_STATE": str(self.state), "FAKE_QUEUE": str(self.queue)}

    def argv(self, *subcommand):
        return ["--merge-queue-file", str(self.queue), "--merge-batches-directory",
                str(self.batches), "--merge-program-outputs-directory", str(self.outputs),
                "--merge-program", str(self.merge_program), "--follow-up-program",
                str(self.follow_up), "--gh", str(self.gh), *subcommand]

    def run(self, *subcommand, extra_environment=None):
        saved = dict(os.environ)
        os.environ.update(self.environment, **(extra_environment or {}))
        output = io.StringIO()
        runner = program.MergeQueuePullRequestMergeBatchRunner
        real_check = getattr(runner, "changes_only_docs_prose", None)
        real_seconds = program.SECONDS_BETWEEN_NEXT_MERGE_MAY_START_CHECKS
        program.SECONDS_BETWEEN_NEXT_MERGE_MAY_START_CHECKS = 0.02
        if self.prose_only_heads is not None:
            # As the real check: from a head to itself nothing changes, so it reads prose-only.
            runner.changes_only_docs_prose = (
                lambda queue, merge_base, head: head in self.prose_only_heads
                or merge_base == head)
        try:
            with contextlib.redirect_stdout(output):
                exit_code = program.main(self.argv(*subcommand))
        finally:
            program.SECONDS_BETWEEN_NEXT_MERGE_MAY_START_CHECKS = real_seconds
            os.environ.clear()
            os.environ.update(saved)
            if self.prose_only_heads is not None:
                if real_check is None:
                    del runner.changes_only_docs_prose
                else:
                    runner.changes_only_docs_prose = real_check
        return exit_code, output.getvalue()

    def queue_text(self):
        return self.queue.read_text()

    def gh_calls(self, prefix):
        log = Path(str(self.state) + ".gh-calls")
        return [line for line in log.read_text().splitlines()
                if " ".join(json.loads(line)).startswith(prefix)]

    def merge_calls(self):
        log = Path(str(self.state) + ".merge-calls")
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def merge_call_details(self):
        log = Path(str(self.state) + ".merge-call-details")
        return ({entry["number"]: entry for entry in map(json.loads, log.read_text().splitlines())}
                if log.exists() else {})

    def in_progress_seen_by_run_of(self, number):
        seen = Path(f"{self.state}.in-progress-seen-by-run-{number}")
        return seen.read_text() if seen.exists() else None

    def records_left(self):
        records = self.outputs / program.merge_program.AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME
        return sorted(str(path.relative_to(records)) for path in records.rglob("*.json"))

    def notices(self):
        directory = self.batches / program.MERGE_BATCH_OUTCOME_NOTICES_FOR_MERGE_LANE_2_DIRECTORY_NAME
        return ({path.name: path.read_text() for path in sorted(directory.iterdir())}
                if directory.is_dir() else {})

    def stop_text(self):
        stop_file = self.outputs / STOP_FILE_NAME
        return stop_file.read_text() if stop_file.is_file() else None


def approved(number, head, author="author-seat", hold=""):
    return f"{hold}{number} {head} {QUEUED} {author} (round 1)"


def merging_cases(scratch):
    case = Case(scratch, "merges-in-order",
                [approved(10, A), approved(11, B, hold="HOLD-user-approval "), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    calls = case.merge_calls()
    check("a merge batch merges the waiting lines in order, passes over a held one, and appends "
          "a MERGED line for each",
          exit_code == 0 and [call[0] for call in calls] == ["10", "12"]
          and f"MERGED 10 {'10'.rjust(40, 'e')}\n" in case.queue_text()
          and f"MERGED 12 {'12'.rjust(40, 'e')}\n" in case.queue_text()
          and "MERGED 11" not in case.queue_text() and "DONE: nothing left to merge" in output,
          f"{calls}\n{case.queue_text()}\n{output}")
    check("the merge program is given the pull request and its queued nn-head-commit, and no time",
          calls == [["10", A], ["12", C]], calls)
    notices = case.notices()
    check("each merge writes a MERGED notice naming the author, with what the follow-up program's tick-and-file "
          "subcommand, given the author agent-seat, printed",
          notices.get(f"merged-10-{'10'.rjust(40, 'e')[:12]}.txt", "").startswith(
              f"MERGED 10 {'10'.rjust(40, 'e')} author-seat\n#follow_up_request pull request 10\n1. fix-later: something\n"
              f"run with: {program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND} --author-agent-seat author-seat\n"),
          notices)
    check("a merge that went on leaves no in-progress file",
          not (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists())

    case = Case(scratch, "stacked", [approved(11, B), approved(10, A)],
                {"10": pr(A), "11": pr(B, base="topic-10")},
                merge_outcomes={"10": {"exit": 0, "merged": True, "retargets": ["11"]}},
                branches={"topic-10": [10]})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a pull request stacked on an open one is passed over, and merges in the next pass "
          "once the one below it merges and it is retargeted to main",
          [call[0] for call in case.merge_calls()] == ["10", "11"]
          and "stacked on topic-10" in output and "HELD 11" not in case.queue_text(),
          f"{case.merge_calls()}\n{output}")

    case = Case(scratch, "base-not-a-pull-request", [approved(10, A)],
                {"10": pr(A, base="gone-branch")})
    case.run("merge-batch-run-in-queue-order")
    check("a base branch that is no open pull request's branch gets a HELD line and notice",
          "HELD 10 base branch gone-branch is not main and is not the branch of exactly one "
          "open pull request" in case.queue_text()
          and case.notices().get("held-10.txt", "").startswith("HELD 10 author author-seat\n")
          and case.merge_calls() == [], case.queue_text())

    case = Case(scratch, "github-states", [approved(10, A), approved(11, B), approved(12, C)],
                {"10": {**pr(A, state="MERGED"), "mergeCommit": {"oid": "f" * 40}},
                 "11": pr(B, state="CLOSED"), "12": pr(MOVED)})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("merged already, closed and moved each get their queue line, and the batch goes on",
          exit_code == 0 and case.merge_calls() == []
          and f"MERGED 10 {'f' * 40} (merged on GitHub outside the merge queue)" in case.queue_text()
          and "HELD 11 closed on GitHub" in case.queue_text()
          and f"HELD 12 nn-head-commit moved to {MOVED}" in case.queue_text(), case.queue_text())

    case = Case(scratch, "refused", [approved(10, A), approved(11, B), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)},
                merge_outcomes={
                    "10": {"exit": 1, "output": "STOP: not merged: mergeStateStatus is DIRTY"},
                    "11": {"exit": 1, "output": "GATE REFUSED (#11): the approval covers x"}})
    case.run("merge-batch-run-in-queue-order")
    check("a DIRTY refusal and any other refusal each get a HELD line, and the batch goes on",
          "HELD 10 conflicts with main (mergeStateStatus DIRTY)" in case.queue_text()
          and "HELD 11 refused: GATE REFUSED (#11): the approval covers x" in case.queue_text()
          and "MERGED 12" in case.queue_text(), case.queue_text())

    case = Case(scratch, "follow-up-fails", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)})
    case.run("merge-batch-run-in-queue-order", extra_environment={"FAKE_FOLLOW_UP_FAILS": "1"})
    notice = next(iter(case.notices().values()), "")
    check("a follow-up program that fails is reported in the MERGED notice, with the command to run by hand, and the "
          "batch goes on",
          "The follow-up program exited 1; run it by hand" in notice
          and f" 10 {program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND} --author-agent-seat author-seat\n" in notice
          and "MERGED 11" in case.queue_text(), notice)

    case = Case(scratch, "merge-only", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)})
    case.run("merge-batch-run-in-queue-order", "--merge-only", "11")
    check("--merge-only merges the named pull request first, then the rest in order",
          [call[0] for call in case.merge_calls()] == ["11", "10"], case.merge_calls())

    case = Case(scratch, "held-during-a-merge", [approved(10, A), approved(11, B), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)},
                merge_outcomes={"10": {"exit": 0, "merged": True,
                                       "queue_append": [approved(11, B, hold="HOLD-lane ")]}})
    case.run("merge-batch-run-in-queue-order")
    check("a HOLD- line appended while an earlier pull request merges holds that pull request "
          "in the same pass",
          [call[0] for call in case.merge_calls()] == ["10", "12"]
          and "MERGED 11" not in case.queue_text(), f"{case.merge_calls()}\n{case.queue_text()}")

    case = Case(scratch, "merge-only-stacked", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B, base="topic-12")}, branches={"topic-12": [12]})
    case.run("merge-batch-run-in-queue-order", "--merge-only", "11")
    stop = case.stop_text() or ""
    check("a --merge-only pull request that is stacked and passed over stops the batch, with "
          "the stop file and a stopped notice, and nothing else merges",
          case.merge_calls() == []
          and "pull request 11, named by --merge-only to merge first, did not merge" in stop
          and "passed over" in stop
          and any(name.startswith("stopped-") for name in case.notices()),
          f"{case.merge_calls()}\n{stop}\n{case.notices()}")

    case = Case(scratch, "merge-only-refused", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                merge_outcomes={"11": {"exit": 1, "output": "GATE REFUSED (#11): the approval covers x"}})
    case.run("merge-batch-run-in-queue-order", "--merge-only", "11")
    stop = case.stop_text() or ""
    check("a --merge-only pull request the gate refuses gets its HELD line, then stops the "
          "batch before any other pull request merges",
          [call[0] for call in case.merge_calls()] == ["11"]
          and "HELD 11 refused: GATE REFUSED (#11)" in case.queue_text()
          and "MERGED 10" not in case.queue_text()
          and "did not merge with a passing after-merge test run" in stop and "HELD 11" in stop,
          f"{case.merge_calls()}\n{case.queue_text()}\n{stop}")

    case = Case(scratch, "merge-only-merged-outside", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": {**pr(B, state="MERGED"), "mergeCommit": {"oid": "f" * 40}}})
    case.run("merge-batch-run-in-queue-order", "--merge-only", "11")
    stop = case.stop_text() or ""
    check("a --merge-only pull request already merged outside the merge queue stops the batch, "
          "since its after-merge test run was not seen",
          case.merge_calls() == [] and "this program did not see its after-merge test run" in stop,
          f"{case.merge_calls()}\n{stop}")

    case = Case(scratch, "appended-after-the-last-pass", [approved(10, A)],
                {"10": pr(A), "11": pr(B)})
    real_one_pass = program.MergeQueuePullRequestMergeBatchRunner.one_pass
    passes = []

    def one_pass_then_another_seat_appends(self, merge_only):
        appended = real_one_pass(self, merge_only)
        passes.append(appended)
        if len(passes) == 2:
            with open(self.arguments.merge_queue_file, "a") as queue:
                queue.write(approved(11, B) + "\n")
        return appended
    program.MergeQueuePullRequestMergeBatchRunner.one_pass = one_pass_then_another_seat_appends
    try:
        case.run("merge-batch-run-in-queue-order")
    finally:
        program.MergeQueuePullRequestMergeBatchRunner.one_pass = real_one_pass
    check("a line appended after the last pass read the file, before the lock is released, is "
          "merged by another pass",
          [call[0] for call in case.merge_calls()] == ["10", "11"], (passes, case.merge_calls()))

    case = Case(scratch, "another-batch-takes-the-lock", [approved(10, A)],
                {"10": pr(A), "11": pr(B)})
    real_flock = program.fcntl.flock
    flock_calls = []

    def another_batch_takes_it_after_the_release(lock, operation):
        flock_calls.append(operation)
        if operation == fcntl.LOCK_UN:
            with open(case.queue, "a") as queue:
                queue.write(approved(11, B) + "\n")
        if len(flock_calls) > 1 and operation == fcntl.LOCK_EX | fcntl.LOCK_NB:
            raise BlockingIOError
        return real_flock(lock, operation)
    program.fcntl.flock = another_batch_takes_it_after_the_release
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        program.fcntl.flock = real_flock
    check("when another merge batch takes the lock after this one released it, this one exits "
          "0 and leaves the new line to it",
          exit_code == 0 and [call[0] for call in case.merge_calls()] == ["10"]
          and "DONE" not in output, f"{flock_calls}\n{output}")

    case = Case(scratch, "held-while-chosen-and-checked", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                gh_queue_appends={"pr view 10": [
                    approved(10, A, hold="HOLD-wait-for-its-lane ")]})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a HOLD- line a lane appends after a pull request was chosen, before its merge program "
          "starts, holds it, and the batch chooses again and merges the next one",
          exit_code == 0 and [call[0] for call in case.merge_calls()] == ["11"]
          and "MERGED 10" not in case.queue_text(), f"{case.queue_text()}\n{output}")

    case = Case(scratch, "queue-unreadable-after-another-batch-takes-the-lock", [approved(10, A)],
                {"10": pr(A)})
    in_progress = case.batches / program.MERGE_IN_PROGRESS_FILE_NAME

    def another_batch_starts_a_merge_after_the_release(lock, operation):
        result = real_flock(lock, operation)
        if operation == fcntl.LOCK_UN:
            in_progress.write_text("pull request 11, started 2026-11-26T09:00:00Z\n")
            case.queue.rename(case.queue.with_name("moved-away.txt"))
        return result
    program.fcntl.flock = another_batch_starts_a_merge_after_the_release
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        program.fcntl.flock = real_flock
    check("a batch that stops on a file error after releasing merge-batch.lock writes the stop "
          "file but leaves the in-progress file of the batch that took the lock",
          exit_code == 1 and in_progress.exists() and case.stop_text() is not None,
          f"{output}\n{case.stop_text()}")

    case = Case(scratch, "reapproved-while-checked", [approved(10, A)], {"10": pr(MOVED)},
                gh_queue_appends={"pr view 10": [approved(10, MOVED)]})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a new approved line a lane appends while the old line is checked is not put behind a "
          "HELD line, and is read again at once and merged",
          exit_code == 0 and "HELD 10" not in case.queue_text()
          and case.merge_calls() == [["10", MOVED]] and case.notices().get("held-10.txt") is None,
          f"{case.queue_text()}\n{case.merge_calls()}\n{output}")

    for name, appended_meanwhile in (
            ("held-and-reapproved-with-equal-text-while-checked",
             [approved(10, A, hold="HOLD-x "), approved(10, A)]),
            ("reapproved-with-equal-text-while-checked", [approved(10, A)])):
        case = Case(scratch, name, [approved(10, A)], {"10": pr(A)})
        real_pull_request = program.MergeQueuePullRequestMergeBatchRunner.pull_request
        reads = []

        def stale_first_read_while_a_lane_appends(self, number):
            reads.append(number)
            if len(reads) > 1:
                return real_pull_request(self, number)
            with open(self.arguments.merge_queue_file, "a") as queue:
                queue.writelines(line + "\n" for line in appended_meanwhile)
            return pr(A, base="old-base")
        program.MergeQueuePullRequestMergeBatchRunner.pull_request = stale_first_read_while_a_lane_appends
        try:
            exit_code, output = case.run("merge-batch-run-in-queue-order")
        finally:
            program.MergeQueuePullRequestMergeBatchRunner.pull_request = real_pull_request
        check(f"{name}: no HELD line is put behind a new approval whose text equals the checked "
              f"line's, and the new one is read again and merged",
              exit_code == 0 and "HELD 10" not in case.queue_text()
              and [call[0] for call in case.merge_calls()] == ["10"]
              and case.notices().get("held-10.txt") is None,
              f"{case.queue_text()}\n{case.merge_calls()}\n{output}")

    case = Case(scratch, "checked-line-held-in-place", [approved(10, A)], {"10": pr(MOVED)})
    real_pull_request = program.MergeQueuePullRequestMergeBatchRunner.pull_request

    def read_while_a_lane_holds_the_line_in_place(self, number):
        case.queue.write_text("HOLD-x " + approved(10, A) + "\n")
        return real_pull_request(self, number)
    program.MergeQueuePullRequestMergeBatchRunner.pull_request = read_while_a_lane_holds_the_line_in_place
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        program.MergeQueuePullRequestMergeBatchRunner.pull_request = real_pull_request
    check("a checked line a lane holds in place gets no HELD line, though its place is the same",
          exit_code == 0 and "HELD 10" not in case.queue_text() and case.merge_calls() == [],
          f"{case.queue_text()}\n{output}")

    case = Case(scratch, "stacked-before-a-line-appended-meanwhile",
                [approved(11, B), approved(10, A)],
                {"10": pr(A), "11": pr(B, base="topic-10"), "12": pr(C)},
                merge_outcomes={"10": {"exit": 0, "merged": True, "retargets": ["11"],
                                       "queue_append": [approved(12, C)]}},
                branches={"topic-10": [10]})
    case.run("merge-batch-run-in-queue-order")
    check("a stacked pull request passed over is tried again after the merge below it, before a "
          "line appended during that merge",
          [call[0] for call in case.merge_calls()] == ["10", "11", "12"], case.merge_calls())

    case = Case(scratch, "merge-only-refused-then-reapproved", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                merge_outcomes={"11": {"exit": 1, "output": "GATE REFUSED (#11): the approval covers x"}})
    real_held = program.MergeQueuePullRequestMergeBatchRunner.held

    def held_then_a_lane_reapproves(self, number, *rest):
        appended = real_held(self, number, *rest)
        with open(self.arguments.merge_queue_file, "a") as queue:
            queue.write(approved(number, B) + "\n")
        return appended
    program.MergeQueuePullRequestMergeBatchRunner.held = held_then_a_lane_reapproves
    try:
        case.run("merge-batch-run-in-queue-order", "--merge-only", "11")
    finally:
        program.MergeQueuePullRequestMergeBatchRunner.held = real_held
    stop = case.stop_text() or ""
    check("a --merge-only stop names the outcome the merge batch saw, even when a lane appends "
          "a new line for that pull request before the stop",
          "HELD 11 refused: GATE REFUSED (#11)" in stop and "stacked" not in stop, stop)


def head(number):
    return f"{number:x}".rjust(40, "0")


def merged_order(case):
    return [int(call[0]) for call in case.merge_calls()]


def merge_order_cases(scratch):
    case = Case(scratch, "high-priority-first", [approved(10, A), approved(11, B), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)}, high_priority=[12, 11],
                prose_only_heads={A})
    case.run("merge-batch-run-in-queue-order")
    check("pull requests labeled high-priority merge first, oldest first, even before a "
          "prose-only one", merged_order(case) == [11, 12, 10], merged_order(case))

    case = Case(scratch, "prose-only-before-code", [approved(10, A), approved(11, B), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)}, prose_only_heads={B, C})
    case.run("merge-batch-run-in-queue-order")
    check("the oldest prose-only line merges before any code line",
          merged_order(case) == [11, 12, 10], merged_order(case))

    numbers = [10, 11, 12, 13, 14, 15]
    case = Case(scratch, "code-after-three-prose-only", [approved(n, head(n)) for n in numbers],
                {str(n): pr(head(n)) for n in numbers},
                prose_only_heads={head(n) for n in (10, 11, 12, 13)})
    case.run("merge-batch-run-in-queue-order")
    check("after three prose-only merges in a row the oldest code line merges, then prose-only "
          "again", merged_order(case) == [10, 11, 12, 14, 13, 15], merged_order(case))

    numbers = [10, 11, 12, 13, 14]
    case = Case(scratch, "count-carries-to-the-next-batch",
                [approved(n, head(n)) for n in (10, 11, 12)],
                {str(n): pr(head(n)) for n in numbers},
                prose_only_heads={head(n) for n in (10, 11, 12, 13)})
    case.run("merge-batch-run-in-queue-order")
    with open(case.queue, "a") as queue:
        queue.write(approved(13, head(13)) + "\n" + approved(14, head(14)) + "\n")
    case.run("merge-batch-run-in-queue-order")
    check("the count of prose-only merges in a row carries from one merge batch to the next",
          merged_order(case) == [10, 11, 12, 14, 13], merged_order(case))

    case = Case(scratch, "count-file-malformed", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)}, prose_only_heads={B})
    case.batches.mkdir()
    (case.batches / "merge-batch-prose-only-merges-in-a-row.txt").write_text("three\n")
    case.run("merge-batch-run-in-queue-order")
    check("a count file that holds no count stops the merge batch, naming the file",
          case.merge_calls() == [] and "not a count of 0 or more" in (case.stop_text() or "")
          and "merge-batch-prose-only-merges-in-a-row.txt" in case.stop_text(),
          f"{case.merge_calls()}\n{case.stop_text()}")

    case = Case(scratch, "count-file-malformed-one-line-waiting", [approved(10, A)],
                {"10": pr(A)}, prose_only_heads={A})
    case.batches.mkdir()
    (case.batches / "merge-batch-prose-only-merges-in-a-row.txt").write_text("three\n")
    case.run("merge-batch-run-in-queue-order")
    check("a count file that holds no count stops the merge batch before the merge, also when "
          "one line waits and no choice is made",
          case.merge_calls() == [] and "not a count of 0 or more" in (case.stop_text() or ""),
          f"{case.merge_calls()}\n{case.stop_text()}")

    numbers = [10, 11, 12, 13, 14]
    case = Case(scratch, "code-merges-count-as-code-once-merged",
                [approved(n, head(n)) for n in (10, 11, 12)],
                {str(n): pr(head(n)) for n in numbers}, prose_only_heads={head(13)})
    case.run("merge-batch-run-in-queue-order")
    with open(case.queue, "a") as queue:
        queue.write(approved(13, head(13)) + "\n" + approved(14, head(14)) + "\n")
    case.run("merge-batch-run-in-queue-order")
    check("whether a line is prose-only is read before it merges, so three code merges leave a "
          "count of 0 and the next prose-only line goes before the next code line",
          merged_order(case) == [10, 11, 12, 13, 14]
          and (case.batches / "merge-batch-prose-only-merges-in-a-row.txt").read_text() == "0\n",
          merged_order(case))

    case = Case(scratch, "code-by-changed-files", [approved(10, A), approved(11, B), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)}, prose_only_heads={C},
                changed_files={"10": ["scripts/tool.py"], "11": ["docs/page.md", "README.md"],
                               "12": ["docs/page.md"]})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    compares = [json.loads(line) for line in case.gh_calls(f"api repos/{program.REPOSITORY}/compare/main...")]
    check("a waiting pull request that GitHub lists as changing a file outside docs/ Markdown is "
          "code with no compare call, until it is the only one waiting",
          merged_order(case) == [12, 10, 11]
          and not any(call[1].endswith(f"...{A}") for call in compares)
          and [call[1] for call in compares].count(f"repos/nedsnodes/nedsnodes/compare/main...{B}") == 1,
          f"{merged_order(case)}\n{compares}")

    case = Case(scratch, "changed-files-read-fails", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)}, prose_only_heads={B},
                changed_files={"10": ["scripts/tool.py"]}, gh_fails=["api graphql"])
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("when GitHub's list of changed files cannot be read, each waiting pull request is "
          "classed by its own compare call, and the log says why",
          merged_order(case) == [11, 10]
          and "the changed files of the waiting pull requests could not be read, so each is "
              "classed by its own compare call: gh api graphql -f exited 1: HTTP 502" in output,
          f"{merged_order(case)}\n{output}")

    case = Case(scratch, "count-written-when-the-merged-notice-fails", [approved(10, A)],
                {"10": pr(A)}, prose_only_heads={A})
    case.batches.mkdir()
    (case.batches / program.MERGE_BATCH_OUTCOME_NOTICES_FOR_MERGE_LANE_2_DIRECTORY_NAME).write_text(
        "a file, not a directory\n")
    count_file = case.batches / "merge-batch-prose-only-merges-in-a-row.txt"
    count_file.write_text("2\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("when the MERGED notice cannot be written, the count is still written, and the stop "
          "names the failed notice", exit_code == 1 and count_file.read_text() == "3\n"
          and "could not write the notice" in (case.stop_text() or ""),
          f"{exit_code}\n{count_file.read_text()!r}\n{case.stop_text()}")

    case = Case(scratch, "merged-notice-and-count-both-fail", [approved(10, A)],
                {"10": pr(A)}, prose_only_heads={A})
    case.batches.mkdir()
    (case.batches / program.MERGE_BATCH_OUTCOME_NOTICES_FOR_MERGE_LANE_2_DIRECTORY_NAME).write_text(
        "a file, not a directory\n")
    count_file = case.batches / "merge-batch-prose-only-merges-in-a-row.txt"
    count_file.write_text("2\n")
    count_file.chmod(0o444)
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        count_file.chmod(0o644)
    check("when both the MERGED notice and the count cannot be written, the stop names both, "
          "the stale count included",
          exit_code == 1 and "could not write the notice" in (case.stop_text() or "")
          and "Also, the count of prose-only merges in a row, 3, could not be written" in (
              case.stop_text() or ""), f"{exit_code}\n{case.stop_text()}")

    case = Case(scratch, "count-file-unwritable-after-a-merge", [approved(10, A)],
                {"10": pr(A)}, prose_only_heads={A})
    case.batches.mkdir()
    count_file = case.batches / "merge-batch-prose-only-merges-in-a-row.txt"
    count_file.write_text("0\n")
    count_file.chmod(0o444)
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        count_file.chmod(0o644)
    notices = case.notices()
    merge_commit = "10".rjust(40, "e")
    check("a count that cannot be written after a merge stops the merge batch after the MERGED "
          "notice is written, and the stop says the pull request merged",
          exit_code == 1 and f"merged-10-{merge_commit[:12]}.txt" in notices
          and f"pull request 10 merged as {merge_commit} and its MERGED notice is written, but "
              f"the count of prose-only merges in a row, 1, could not be written" in (
              case.stop_text() or ""),
          f"{exit_code}\n{sorted(notices)}\n{case.stop_text()}")

    case = Case(scratch, "count-file-unwritable-after-a-merge-that-stops",
                [approved(10, A)], {"10": pr(A)}, prose_only_heads={A},
                merge_outcomes={"10": {"exit": 3, "merged": True}})
    case.batches.mkdir()
    count_file = case.batches / "merge-batch-prose-only-merges-in-a-row.txt"
    count_file.write_text("0\n")
    count_file.chmod(0o444)
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        count_file.chmod(0o644)
    stopped = "".join(text for name, text in case.notices().items() if name.startswith("stopped-"))
    check("when the merge program stops after the merge and the count cannot be written, the "
          "stop keeps the merge notice and adds the count's failure",
          exit_code == 1 and f"Pull request 10 merged as {merge_commit}" in stopped
          and "#follow_up_request pull request 10" in stopped
          and "Also, the count of prose-only merges in a row, 1, could not be written" in stopped,
          f"{exit_code}\n{stopped}")

    case = Case(scratch, "label-read-fails", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)}, gh_fails=["pr list --repo nedsnodes/nedsnodes --label"])
    case.run("merge-batch-run-in-queue-order")
    check("a failed read of the high-priority label stops the merge batch, quoting gh's error",
          case.merge_calls() == [] and "gh pr list --repo exited 1: HTTP 502" in (
              case.stop_text() or ""), f"{case.merge_calls()}\n{case.stop_text()}")

    case = Case(scratch, "prose-only-unreadable", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)}, prose_only_heads={B},
                gh_fails=[f"api repos/nedsnodes/nedsnodes/compare/main...{B}"])
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a pull request whose files cannot be read counts as code, and the log says why",
          merged_order(case) == [10, 11]
          and f"pull request 11: whether {B} is prose-only could not be read, so it counts as "
              f"code: gh api repos/nedsnodes/nedsnodes/compare/main...{B} --jq exited 1: HTTP 502" in output,
          f"{merged_order(case)}\n{output}")

    case = Case(scratch, "prose-only-merge-base-garbled", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)}, prose_only_heads={B},
                gh_garbles=[f"api repos/nedsnodes/nedsnodes/compare/main...{B}"])
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a merge base GitHub gives that is not a commit makes the line count as code, and the "
          "log says what GitHub gave",
          merged_order(case) == [10, 11]
          and f"pull request 11: whether {B} is prose-only could not be read, so it counts as "
              f"code: GitHub gave '<html>502</html>' as its merge base with main" in output,
          f"{merged_order(case)}\n{output}")

    repository = scratch / "prose-only-check-repository"
    repository.mkdir()

    def git(*arguments):
        return subprocess.run(["git", "-C", str(repository), *arguments], check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit_from(base, path, text):
        git("checkout", "-q", "--detach", base)
        (repository / path).parent.mkdir(parents=True, exist_ok=True)
        (repository / path).write_text(text)
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", path)
        return git("rev-parse", "HEAD")
    git("init", "-q")
    page = "# Page\n\nProse.\n\n```\ncode\n```\n"
    (repository / "docs").mkdir()
    (repository / "docs" / "page.md").write_text(page)
    (repository / "README.md").write_text("Prose.\n")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    base = git("rev-parse", "HEAD")
    fenced = commit_from(base, "docs/page.md", page.replace("code", "other code"))
    outside_docs = commit_from(base, "README.md", "Other prose.\n")
    not_markdown = commit_from(base, "docs/tool.txt", "text\n")
    prose = commit_from(base, "docs/page.md", page.replace("Prose.", "Other prose."))
    lines = [(10, fenced), (11, outside_docs), (12, not_markdown), (13, prose)]
    case = Case(scratch, "prose-only-from-the-queued-commit",
                [approved(number, commit) for number, commit in lines],
                {str(number): pr(commit) for number, commit in lines},
                merge_bases={commit: base for _, commit in lines})
    real_repository = getattr(program, "REPOSITORY_ROOT", None)
    program.REPOSITORY_ROOT = repository
    try:
        case.run("merge-batch-run-in-queue-order")
    finally:
        program.REPOSITORY_ROOT = real_repository
    check("prose-only is read from the queued commit: only Markdown under docs/ changed outside "
          "fenced code is prose-only, and a fenced-code change, Markdown outside docs/ and any "
          "other file under docs/ are code", merged_order(case) == [13, 10, 11, 12],
          merged_order(case))

    # A commit that only the classification checkout's origin holds is fetched, by commit and
    # without FETCH_HEAD; one that no repository holds counts as code, with git's error logged.
    origin = scratch / "prose-only-check-origin"
    subprocess.run(["git", "clone", "-q", "--bare", str(repository), str(origin)], check=True)
    elsewhere = scratch / "prose-only-check-elsewhere"
    subprocess.run(["git", "clone", "-q", "--no-checkout", str(origin), str(elsewhere)], check=True)
    subprocess.run(["git", "-C", str(elsewhere), "checkout", "-q", "--detach", base], check=True)
    (elsewhere / "docs" / "page.md").write_text(page.replace("Prose.", "Prose fetched."))
    subprocess.run(["git", "-C", str(elsewhere), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "-am", "only in origin"], check=True)
    only_in_origin = subprocess.run(["git", "-C", str(elsewhere), "rev-parse", "HEAD"], check=True,
                                    capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "-C", str(elsewhere), "push", "-q", "origin",
                    f"{only_in_origin}:refs/heads/only-in-origin"], check=True)
    git("remote", "add", "origin", str(origin))
    nowhere = "f" * 40
    lines = [(20, outside_docs), (21, nowhere), (22, only_in_origin)]
    case = Case(scratch, "prose-only-fetches-a-missing-commit",
                [approved(number, commit) for number, commit in lines],
                {str(number): pr(commit) for number, commit in lines},
                merge_bases={commit: base for _, commit in lines})
    program.REPOSITORY_ROOT = repository
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        program.REPOSITORY_ROOT = real_repository
    check("a queued commit missing from the classification checkout is fetched from its origin "
          "and classed, and the fetch writes no FETCH_HEAD",
          merged_order(case)[:1] == [22] and not (repository / ".git" / "FETCH_HEAD").exists(),
          f"{merged_order(case)}\n{output}")
    check("a queued commit no repository holds counts as code, and the log names the failed fetch",
          f"pull request 21: whether {nowhere} is prose-only could not be read, so it counts as "
          f"code: git fetch of {nowhere} in {repository} exited" in output, output)


def stopping_cases(scratch):
    case = Case(scratch, "exit-3", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                merge_outcomes={"10": {"exit": 3, "merged": True,
                                       "output": "FAIL scripts/x-test.py\nSUMMARY: 1 failed"}})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    check("a merge that exits 3 is recorded MERGED, stops the batch with a STOPPED notice "
          "quoting its FAIL and SUMMARY lines, and merges nothing after it",
          exit_code == 0 and "MERGED 10" in case.queue_text()
          and [call[0] for call in case.merge_calls()] == ["10"]
          and len(stopped) == 1 and stopped[0].startswith(
              "STOPPED pull request 10: the merge program exited 3 and GitHub says MERGED: it "
              "merged, but a step after the merge")
          and "FAIL scripts/x-test.py" in stopped[0] and "SUMMARY: 1 failed" in stopped[0],
          f"{case.queue_text()}\n{stopped}\n{output}")
    check("a merge that exits 3 after GitHub shows it merged puts its merge commit, author and "
          "follow-up request in the STOPPED notice, since resuming never reaches it again",
          stopped and f"Pull request 10 merged as {'10'.rjust(40, 'e')}; its author agent-seat is author-seat." in stopped[0]
          and "#follow_up_request pull request 10" in stopped[0], stopped)
    exit_code, output = case.run("merge-batch-start")
    check("merge-batch-start starts nothing while the stop file exists, quotes it, and names "
          "the newest stopped notice",
          exit_code == 0 and output.startswith("STOPPED: ") and "exited 3" in output
          and "Handle its stopped notice, " in output and "stopped-" in output, output)
    exit_code, output = case.run("merge-batch-start", "--quiet")
    check("with --quiet, a start the stop file prevents prints nothing", output == "", output)

    for name, outcome, says in (
            ("exit-0-not-merged", {"exit": 0, "merged": False}, "exited 0 and GitHub says OPEN"),
            ("exit-1-merged", {"exit": 1, "merged": True}, "exited 1 and GitHub says MERGED"),
            ("exit-2", {"exit": 2}, "exited 2 and GitHub says OPEN"),
            ("exit-4", {"exit": 4}, "exited 4 and GitHub says OPEN")):
        case = Case(scratch, name, [approved(10, A), approved(11, B)], {"10": pr(A), "11": pr(B)},
                    merge_outcomes={"10": outcome})
        case.run("merge-batch-run-in-queue-order")
        check(f"{name}: the batch stops, the stop file exists, a STOPPED notice says why, and "
              f"nothing merges after it",
              case.stop_text() and len(case.merge_calls()) == 1
              and any(text.startswith("STOPPED ") and says in text
                      for text in case.notices().values())
              and not (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists(),
              f"{case.stop_text()}\n{case.notices()}")

    case = Case(scratch, "github-read-fails", [approved(10, A)], {"10": pr(A)},
                gh_fails=["pr view 10"])
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a GitHub read that fails stops the batch, quoting gh's error, and exits 1",
          exit_code == 1 and "gh pr view 10 exited 1: HTTP 502: bad gateway" in (case.stop_text() or ""),
          f"exit {exit_code}\n{case.stop_text()}")
    check("a GitHub read that fails with HTTP 502 is run once more, and no third time",
          len(case.gh_calls("pr view 10")) == 2, case.gh_calls("pr view 10"))

    for what, read in (("a pull request's state", "pr view 10"),
                       ("the high-priority list", "pr list --repo nedsnodes/nedsnodes --label"),
                       ("a merge base", f"api repos/nedsnodes/nedsnodes/compare/main...{A}")):
        case = Case(scratch, f"read-fails-once-{what.replace(' ', '-')}", [approved(10, A), approved(11, B)],
                    {"10": pr(A), "11": pr(B)}, prose_only_heads={A, B}, gh_fails_once=[read])
        exit_code, output = case.run("merge-batch-run-in-queue-order")
        check(f"a read of {what} that fails once with HTTP 504 is run once more, and the batch merges",
              exit_code == 0 and case.stop_text() is None and len(case.merge_calls()) == 2
              and "could not be read" not in output and len(case.gh_calls(read)) >= 2,
              f"exit {exit_code}\n{case.stop_text()}\n{output}")
    case = Case(scratch, "read-fails-once-base-branch", [approved(10, A)], {"10": pr(A, base="topic")},
                branches={"topic": [11]}, gh_fails_once=["pr list --repo nedsnodes/nedsnodes --head"])
    case.run("merge-batch-run-in-queue-order")
    check("a read of the base branch's pull requests that fails once with HTTP 504 is run once more",
          case.stop_text() is None and len(
              case.gh_calls("pr list --repo nedsnodes/nedsnodes --head")) >= 2, case.stop_text())

    case = Case(scratch, "github-read-not-json", [approved(10, A)], {"10": pr(A)},
                gh_garbles=["pr view 10"])
    case.run("merge-batch-run-in-queue-order")
    check("a GitHub read that prints what is not JSON stops the batch, quoting it",
          "printed what is not JSON: '<html>502</html>" in (case.stop_text() or ""),
          case.stop_text())

    case = Case(scratch, "queue-unwritable", [approved(10, A)], {"10": pr(A)})
    case.queue.chmod(0o444)
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a merge queue file that cannot be appended to stops the batch, naming the error, "
          "and exits 1",
          exit_code == 1 and "Permission denied" in (case.stop_text() or ""),
          f"exit {exit_code}\n{case.stop_text()}")

    case = Case(scratch, "branch-list-fails", [approved(10, A)], {"10": pr(A, base="topic")},
                gh_fails=["pr list"])
    case.run("merge-batch-run-in-queue-order")
    check("a failed read of the base branch's pull requests stops the batch",
          "gh pr list --repo exited 1" in (case.stop_text() or ""), case.stop_text())

    case = Case(scratch, "unknown-line", [approved(10, A), "SOMETHING 10 odd"], {"10": pr(A)})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a line of no known kind stops the batch, naming its number, and exits 0, since the "
          "file was read",
          exit_code == 0 and "line 2 of " in (case.stop_text() or "")
          and "'SOMETHING 10 odd'" in case.stop_text() and case.merge_calls() == [],
          case.stop_text())

    case = Case(scratch, "stop-file-before-the-pass", [approved(10, A)], {"10": pr(A)})
    (case.outputs / STOP_FILE_NAME).write_text("the GHI-MD edit merge job's merge exited 3\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    check("a stop file written by another caller ends the batch before its next merge, with a "
          "STOPPED notice quoting it, and leaves the stop file as it was",
          exit_code == 0 and case.merge_calls() == [] and len(stopped) == 1
          and "written outside this merge batch, says: the GHI-MD edit merge job's merge exited 3"
          in stopped[0]
          and case.stop_text() == "the GHI-MD edit merge job's merge exited 3\n"
          and "the stop file exists, so the merge batch ends" in output,
          f"{output}\n{case.notices()}")

    case = Case(scratch, "merge-only-not-waiting", [approved(10, A)], {"10": pr(A)})
    case.run("merge-batch-run-in-queue-order", "--merge-only", "99")
    check("--merge-only naming a pull request that is not waiting stops the batch",
          "pull request 99, named by --merge-only, is not waiting" in (case.stop_text() or ""),
          case.stop_text())

    case = Case(scratch, "notice-unwritable", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_BATCH_OUTCOME_NOTICES_FOR_MERGE_LANE_2_DIRECTORY_NAME).write_text("a file, not a directory\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a notice that cannot be written stops the batch, the log says why, and it exits 1",
          exit_code == 1 and "could not write the notice" in output
          and "could not write the notice" in (case.stop_text() or ""),
          f"exit {exit_code}\n{output}\n{case.stop_text()}")

    case = Case(scratch, "stop-file-unwritable", [approved(10, A)], {"10": pr(A)},
                gh_fails=["pr view 10"])
    shutil.rmtree(case.outputs)
    case.outputs.write_text("a file, not a directory\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    check("a stop file that cannot be written is said in the notice and the log, with what to do",
          stopped and "could not be written" in stopped[0] and "append a HOLD- line" in output,
          f"{stopped}\n{output}")

    case = Case(scratch, "stop-file-unwritable-in-progress-kept", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    in_progress = case.batches / program.MERGE_IN_PROGRESS_FILE_NAME
    in_progress.write_text("pull request 9, started 2026-11-25T10:00:00Z\n")
    shutil.rmtree(case.outputs)
    case.outputs.write_text("a file, not a directory\n")
    exit_code, output = case.run("merge-batch-start")
    check("when the stop file cannot be written, the in-progress file is kept, so the next start "
          "still finds that the batch died mid-merge and starts nothing",
          output.startswith("DIED MID-MERGE: ") and in_progress.exists()
          and case.run("merge-batch-start")[1].startswith("DIED MID-MERGE: ")
          and case.merge_calls() == [], f"{output}\n{in_progress.exists()}")
    check("merge-batch-start exits 1 when the dead batch's stop file cannot be written, and "
          "says so instead of saying the stop file now says so",
          exit_code == 1 and "FAILED: the stop file or the stopped notice could not be written"
          in output and "now say so" not in output, f"exit {exit_code}\n{output}")

    case = Case(scratch, "stop-file-unwritable-mid-batch-in-progress-kept", [approved(10, A)],
                {"10": pr(A)}, merge_outcomes={"10": {"exit": 3, "merged": True}})
    (case.outputs / program.merge_program.AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME).mkdir()
    case.outputs.chmod(0o555)
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
        in_progress_kept = (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists()
        next_start = case.run("merge-batch-start")[1]
    finally:
        case.outputs.chmod(0o755)
    check("when a merge batch stops after a merge and cannot write the stop file, it keeps the "
          "in-progress file, so the next start still finds that main is untested",
          exit_code == 1 and [call[0] for call in case.merge_calls()] == ["10"]
          and in_progress_kept and next_start.startswith("DIED MID-MERGE: "),
          f"exit {exit_code}\n{output}\n{in_progress_kept}\n{next_start}")

    case = Case(scratch, "outside-stop-notice-unwritable", [approved(10, A)], {"10": pr(A)})
    (case.outputs / STOP_FILE_NAME).write_text("the GHI-MD edit merge job's merge exited 3\n")
    case.batches.mkdir()
    (case.batches / program.MERGE_BATCH_OUTCOME_NOTICES_FOR_MERGE_LANE_2_DIRECTORY_NAME).write_text("a file, not a directory\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a stop file written outside the batch whose stopped notice cannot be written exits 1, "
          "the log saying why",
          exit_code == 1 and "could not write the notice" in output and case.merge_calls() == [],
          f"exit {exit_code}\n{output}")

    case = Case(scratch, "dead-batch-stop-file-unwritable-run-directly", [approved(10, A)],
                {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 9, started 2026-11-25T10:00:00Z\n")
    shutil.rmtree(case.outputs)
    case.outputs.write_text("a file, not a directory\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("a direct run that finds a dead batch and cannot write the stop file exits 1, and "
          "keeps the in-progress file",
          exit_code == 1 and (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists()
          and case.merge_calls() == [], f"exit {exit_code}\n{output}")

    case = Case(scratch, "resume-command-names-the-directories", [approved(10, A)], {"10": pr(A)},
                merge_outcomes={"10": {"exit": 3, "merged": True}})
    case.run("merge-batch-run-in-queue-order")
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    start_code, start_output = case.run("merge-batch-start")
    named = (f"--merge-queue-file {case.queue} --merge-batches-directory {case.batches} "
             f"--merge-program-outputs-directory {case.outputs} merge-batch-resume")
    check("the resume command in the stopped notice and in merge-batch-start's STOPPED line "
          "names the merge queue file and both directories in use",
          stopped and named in stopped[0] and named in start_output,
          f"{stopped}\n{start_output}")

    case = Case(scratch, "relative-outputs-directory", [approved(10, A)], {"10": pr(A)},
                merge_outcomes={"10": {"exit": 3, "merged": True}})
    relative = case.outputs.relative_to(scratch)
    saved_directory = os.getcwd()
    os.chdir(scratch)
    try:
        argv = case.argv("merge-batch-run-in-queue-order")
        argv[argv.index(str(case.outputs))] = str(relative)
        saved = dict(os.environ)
        os.environ.update(case.environment)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                program.main(argv)
        finally:
            os.environ.clear()
            os.environ.update(saved)
    finally:
        os.chdir(saved_directory)
    check("a relative --merge-program-outputs-directory is made absolute, so the merge program, "
          "run in its own checkout, writes the stop file this program reads",
          "exited 3" in (case.stop_text() or ""), case.stop_text())


def one_directory_alone_cases(scratch):
    for option, kept_option in (("--merge-program-outputs-directory", "--merge-batches-directory"),
                                ("--merge-batches-directory", "--merge-program-outputs-directory")):
        for subcommand in ("merge-batch-start", "merge-batch-resume"):
            case = Case(scratch, f"one-directory-alone{option}-{subcommand}", [approved(10, A)],
                        {"10": pr(A)})
            case.batches.mkdir()
            in_progress = case.batches / program.MERGE_IN_PROGRESS_FILE_NAME
            in_progress.write_text("pull request 9, started 2026-11-25T10:00:00Z\n")
            argv = case.argv(subcommand)
            at = argv.index(kept_option)
            del argv[at:at + 2]
            saved_defaults = (program.DEFAULT_MERGE_BATCHES_DIRECTORY,
                              program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY)
            # The defaults stand for the directories a default run uses.
            program.DEFAULT_MERGE_BATCHES_DIRECTORY = case.batches
            program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY = case.outputs
            launched = []
            saved_popen = program.subprocess.Popen
            program.subprocess.Popen = lambda *arguments, **options: launched.append(arguments)
            errors = io.StringIO()
            try:
                with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
                    program.main(argv)
                exit_code = "ran"
            except SystemExit as refused:
                exit_code = refused.code
            finally:
                program.subprocess.Popen = saved_popen
                (program.DEFAULT_MERGE_BATCHES_DIRECTORY,
                 program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY) = saved_defaults
            check(f"{subcommand} given {option} without {kept_option} exits 2, keeps the in-progress "
                  f"file, writes no stop file and starts nothing",
                  exit_code == 2 and "must be given together" in errors.getvalue()
                  and in_progress.exists() and case.stop_text() is None and launched == []
                  and case.merge_calls() == [],
                  f"exit {exit_code}\n{errors.getvalue()}\n{case.stop_text()} {launched}")

    for default_option, other_option in (("--merge-batches-directory", "--merge-program-outputs-directory"),
                                         ("--merge-program-outputs-directory", "--merge-batches-directory")):
        case = Case(scratch, f"one-directory-default{default_option}", [approved(10, A)], {"10": pr(A)})
        case.batches.mkdir()
        in_progress = case.batches / program.MERGE_IN_PROGRESS_FILE_NAME
        in_progress.write_text("pull request 9, started 2026-11-25T10:00:00Z\n")
        saved_defaults = (program.DEFAULT_MERGE_BATCHES_DIRECTORY,
                          program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY)
        # The option named first is given its default; the other names a directory of its own.
        if default_option == "--merge-batches-directory":
            program.DEFAULT_MERGE_BATCHES_DIRECTORY = case.batches
        else:
            program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY = case.outputs
        launched = []
        saved_popen = program.subprocess.Popen
        program.subprocess.Popen = lambda *arguments, **options: launched.append(arguments)
        errors = io.StringIO()
        try:
            with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
                program.main(case.argv("merge-batch-start"))
            exit_code = "ran"
        except SystemExit as refused:
            exit_code = refused.code
        finally:
            program.subprocess.Popen = saved_popen
            (program.DEFAULT_MERGE_BATCHES_DIRECTORY,
             program.common.DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY) = saved_defaults
        check(f"merge-batch-start given {default_option} as its default and {other_option} as "
              f"another directory exits 2, keeps the in-progress file, writes no stop file and "
              f"starts nothing",
              exit_code == 2 and "is its default and the other is not" in errors.getvalue()
              and in_progress.exists() and case.stop_text() is None and launched == []
              and case.merge_calls() == [],
              f"exit {exit_code}\n{errors.getvalue()}\n{case.stop_text()} {launched}")


def next_merge_decision_cases(scratch):
    case = Case(scratch, "next-merge-decision", [approved(10, A)], {"10": pr(A)})
    queue = program.MergeQueuePullRequestMergeBatchRunner(program.parse_arguments(case.argv("merge-batch-list-waiting")))
    check("the next merge starts when there is no stop file and no merge program holds its lock",
          queue.next_merge_may_start()[0] == program.NEXT_MERGE_STARTS)
    lock_path = case.outputs / program.merge_program.MERGE_PROGRAM_RUN_LOCK_FILE_NAME
    with open(lock_path, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        held = queue.next_merge_may_start()
    check("the next merge waits while a merge program holds its lock, so a merge or an "
          "after-merge test run it waits for is still going",
          held[0] == program.NEXT_MERGE_WAITS and "is still going" in held[1], held)
    check("the next merge starts once that lock is free again",
          queue.next_merge_may_start()[0] == program.NEXT_MERGE_STARTS)
    (case.outputs / STOP_FILE_NAME).write_text("pull request 9's merge program exited 3\n")
    stopped = queue.next_merge_may_start()
    check("the next merge stops while the stop file exists, quoting it",
          stopped == (program.NEXT_MERGE_STOPS, "pull request 9's merge program exited 3"),
          stopped)

    case = Case(scratch, "waits-then-merges", [approved(10, A)], {"10": pr(A)})
    lock_path = case.outputs / program.merge_program.MERGE_PROGRAM_RUN_LOCK_FILE_NAME
    holder = open(lock_path, "a")
    fcntl.flock(holder, fcntl.LOCK_EX)
    waits = []

    def wait_then_release(seconds):
        waits.append(seconds)
        fcntl.flock(holder, fcntl.LOCK_UN)
    queue = program.MergeQueuePullRequestMergeBatchRunner(
        program.parse_arguments(case.argv("merge-batch-run-in-queue-order")),
        wait=wait_then_release)
    saved = dict(os.environ)
    os.environ.update(case.environment)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            queue.run_in_queue_order(None)
    finally:
        os.environ.clear()
        os.environ.update(saved)
        holder.close()
    check("a merge batch waits while another merge program's test run holds the lock, then "
          "merges",
          waits == [program.SECONDS_BETWEEN_NEXT_MERGE_MAY_START_CHECKS]
          and [call[0] for call in case.merge_calls()] == ["10"], (waits, case.merge_calls()))


def in_background(exit_code=0, **conditions):
    return {"exit": 0, "merged": True, "background": {"exit": exit_code, **conditions}}


def stopped_notices(case):
    return [text for name, text in case.notices().items() if name.startswith("stopped-")]


def after_merge_test_run_in_background_cases(scratch):
    case = Case(scratch, "background-runs-overlap", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                merge_outcomes={"10": in_background(waits_for_merge_calls=2),
                                "11": in_background()})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    details = case.merge_call_details()
    notices = case.notices()
    check("the merge batch merges the next pull request while the previous one's after-merge "
          "test run goes on in the background, passing the record file option to each",
          exit_code == 0 and [call[0] for call in case.merge_calls()] == ["10", "11"]
          and details["11"]["runs_ended"] == []
          and all(entry["in_background"] for entry in details.values()),
          f"{details}\n{output}")
    check("each run that passes gets its MERGED notice once it has ended, and the batch ends "
          "only once every run has, leaving no in-progress file and no record",
          sorted(name.split("-")[1] for name in notices if name.startswith("merged-")) == ["10", "11"]
          and not stopped_notices(case) and "MERGED 10 " in case.queue_text()
          and "MERGED 11 " in case.queue_text() and case.records_left() == []
          and not (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists(),
          f"{notices}\n{case.records_left()}\n{output}")
    check("while a run goes on, the in-progress file names its record",
          "-pr10.json" in (case.in_progress_seen_by_run_of("10") or ""),
          case.in_progress_seen_by_run_of("10"))

    name = "two-merges-after-the-oldest-run-still-going"
    count_wait_seen = scratch / name / "count-wait-seen"
    case = Case(scratch, name,
                [approved(number, head(number)) for number in (10, 11, 12, 13)],
                {str(number): pr(head(number)) for number in (10, 11, 12, 13)},
                merge_outcomes={"10": in_background(waits_for_files=[str(count_wait_seen)]),
                                "11": in_background(),
                                "12": {**in_background(), "merge_waits_for_runs_of": ["11"]},
                                "13": in_background()})
    runner = program.MergeQueuePullRequestMergeBatchRunner
    real_decision = runner.next_merge_may_start

    def decision_seen(self):
        decision = real_decision(self)
        if decision[0] == program.NEXT_MERGE_WAITS and "merges were made after" in decision[1]:
            count_wait_seen.touch()
        return decision
    runner.next_merge_may_start = decision_seen
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        runner.next_merge_may_start = real_decision
    details = case.merge_call_details()
    check("once 2 merges have been made after the merge whose run is the oldest still going, "
          "the next merge waits for that run, counting a later run that has already passed",
          exit_code == 0 and [call[0] for call in case.merge_calls()] == ["10", "11", "12", "13"]
          and "10" not in details["12"]["runs_ended"] and "10" in details["13"]["runs_ended"]
          and "waiting: 2 merges were made after pull request 10's" in output,
          f"{details}\n{output}")

    case = Case(scratch, "background-run-fails",
                [approved(10, A), approved(11, B), approved(12, C)],
                {"10": pr(A), "11": pr(B), "12": pr(C)},
                merge_outcomes={"10": in_background(3, waits_for_merge_calls=2,
                                                    output="SUMMARY: 1 failed\nFAIL x-test.py"),
                                "11": {**in_background(waits_for_a_stopped_notice=True),
                                       "merge_waits_for_runs_of": ["10"]}})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = stopped_notices(case)
    check("a run that fails stops the merge batch with one STOPPED notice naming it, its report "
          "lines and its merge notice, never as a stop file written outside the batch, so "
          "nothing more merges",
          exit_code == 0 and [call[0] for call in case.merge_calls()] == ["10", "11"]
          and len(stopped) == 1 and "pull request 10: the merge program merged it" in stopped[0]
          and "exited 3: it merged, but a step after the merge" in stopped[0]
          and "FAIL x-test.py" in stopped[0] and "Send that agent-seat its merge notice" in stopped[0]
          and "written outside this merge batch" not in stopped[0]
          and case.stop_text() is not None and "MERGED 12" not in case.queue_text(),
          f"{stopped}\n{output}")
    check("after the stop, the batch waits for the run still going, keeping the in-progress file, "
          "and writes its MERGED notice once it passes",
          any(name.startswith("merged-11-") for name in case.notices())
          and not any(name.startswith("merged-10-") for name in case.notices())
          and "-pr11.json" in (case.in_progress_seen_by_run_of("11") or "")
          and not (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists()
          and case.records_left() == [],
          f"{case.notices()}\n{case.in_progress_seen_by_run_of('11')}\n{output}")

    case = Case(scratch, "background-run-killed", [approved(10, A)], {"10": pr(A)},
                merge_outcomes={"10": in_background(killed=True)})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = stopped_notices(case)
    check("a run that ends with no exit code recorded, as when killed, counts as failed",
          exit_code == 0 and len(stopped) == 1
          and program.AFTER_MERGE_TEST_RUN_IN_BACKGROUND_ENDED_WITH_NO_EXIT_CODE_MEANING in stopped[0]
          and case.stop_text() is not None
          and not any(name.startswith("merged-") for name in case.notices()),
          f"{stopped}\n{output}")

    case = Case(scratch, "background-run-killed-stop-file-unwritable", [approved(10, A)],
                {"10": pr(A)}, merge_outcomes={"10": in_background(killed=True)})
    (case.outputs / program.merge_program.AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME).mkdir()
    case.outputs.chmod(0o555)
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
        in_progress_kept = (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists()
        next_start = case.run("merge-batch-start")[1]
    finally:
        case.outputs.chmod(0o755)
    check("when a run in the background does not pass and the stop file cannot be written, the "
          "in-progress file is kept, so the next start still finds that main is untested",
          exit_code == 1 and in_progress_kept and next_start.startswith("DIED MID-MERGE: "),
          f"exit {exit_code}\n{output}\n{in_progress_kept}\n{next_start}")

    case = Case(scratch, "background-record-unreadable", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                merge_outcomes={"10": in_background(garbled_record=True)})
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = stopped_notices(case)
    check("a record that cannot be read stops the merge batch, exit 1, and the batch ends "
          "rather than waiting on it, naming the record for the next batch",
          exit_code == 1 and [call[0] for call in case.merge_calls()] == ["10"]
          and len(stopped) == 1 and "could not be read" in stopped[0]
          and "-pr10.json" in stopped[0] and case.records_left() != []
          and not (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists(),
          f"{stopped}\n{case.records_left()}\n{output}")

    case = Case(scratch, "stop-file-written-by-a-run-still-going", [approved(11, B)],
                {"11": pr(B)})
    queue = program.MergeQueuePullRequestMergeBatchRunner(
        program.parse_arguments(case.argv("merge-batch-run-in-queue-order")))
    queue.records.mkdir(parents=True)
    output_file = queue.records / "1-pr10.out"
    record_file = queue.records / "1-pr10.json"
    record = {"pull_request": 10, "merge_commit": "e" * 40, "process_id": 1,
              "output_file": str(output_file), "exit_code": 3}
    record_file.write_text(json.dumps(record))
    (case.outputs / STOP_FILE_NAME).write_text("pull request 10's merge program exited 3\n")
    with open(output_file, "w") as run_holds:
        fcntl.flock(run_holds, fcntl.LOCK_EX)
        while_going = queue.next_merge_may_start()
    saved = dict(os.environ)
    os.environ.update(case.environment)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            queue.next_merge_may_start()
        once_ended = None
    except program.Stop as stop:
        once_ended = str(stop)
    finally:
        os.environ.clear()
        os.environ.update(saved)
    check("a stop file found while a run in the background is still going waits for that run, "
          "whose end then stops the batch as that run's own failure",
          while_going[0] == program.NEXT_MERGE_WAITS and "still going" in while_going[1]
          and once_ended is not None and "pull request 10: the merge program merged it" in once_ended,
          f"{while_going}\n{once_ended}")

    case = Case(scratch, "resume-while-a-stopped-batch-waits", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.outputs / STOP_FILE_NAME).write_text("pull request 9's merge program exited 3\n")
    with open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX)
        exit_code, output = case.run("merge-batch-resume")
    check("merge-batch-resume, while a stopped batch still holds the lock waiting for its runs, "
          "refuses, says to run again once the log says every run has ended, and keeps the stop "
          "file",
          exit_code == 2 and "the merge batch has stopped, but still holds" in output
          and "says every after-merge test run in the background has ended" in output
          and case.stop_text() is not None, output)

    case = Case(scratch, "merge-only-waits-for-its-run", [approved(10, A), approved(11, B)],
                {"10": pr(A), "11": pr(B)},
                merge_outcomes={"10": in_background(), "11": in_background()})
    exit_code, output = case.run("merge-batch-run-in-queue-order", "--merge-only", "11")
    details = case.merge_call_details()
    check("the pull request --merge-only names merges with its after-merge test run waited for, "
          "and the rest in the background",
          exit_code == 0 and [call[0] for call in case.merge_calls()] == ["11", "10"]
          and not details["11"]["in_background"] and details["10"]["in_background"],
          f"{details}\n{output}")


def starting_cases(scratch):
    case = Case(scratch, "died-mid-merge", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 10, started 2026-11-25T10:00:00Z\n")
    exit_code, output = case.run("merge-batch-start")
    first_notices = case.notices()
    exit_code_again, output_again = case.run("merge-batch-start")
    check("a start that finds the in-progress file with the lock free writes the stop file and "
          "one notice, and starts nothing; a second start writes no second notice",
          exit_code == 0 and output.startswith("DIED MID-MERGE: ") and len(first_notices) == 1
          and "main is untested" in (case.stop_text() or "")
          and output_again.startswith("STOPPED: ") and case.notices() == first_notices
          and case.merge_calls() == [], f"{output}\n{output_again}\n{case.notices()}")

    case = Case(scratch, "died-mid-merge-notice-unwritable", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    in_progress = case.batches / program.MERGE_IN_PROGRESS_FILE_NAME
    in_progress.write_text("pull request 10, started 2026-11-25T10:00:00Z\n")
    notices = case.batches / program.MERGE_BATCH_OUTCOME_NOTICES_FOR_MERGE_LANE_2_DIRECTORY_NAME
    notices.write_text("a file where the notices directory goes\n")
    exit_code, output = case.run("merge-batch-start")
    kept = in_progress.exists()
    notices.unlink()
    exit_code_again, output_again = case.run("merge-batch-start")
    check("a dead batch whose stop file is written but whose stopped notice is not keeps the "
          "in-progress file, so the rerun the FAILED line asks for writes the notice",
          exit_code == 1 and "FAILED: " in output and kept
          and exit_code_again == 0 and output_again.startswith("DIED MID-MERGE: ")
          and any(name.startswith("stopped-") for name in case.notices())
          and not in_progress.exists() and case.merge_calls() == [],
          f"{output}\n{output_again}\n{case.notices()}")

    case = Case(scratch, "died-mid-merge-as-the-merge-program-writes-its-reason",
                [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 9, started 2026-11-25T10:00:00Z\n")
    runner = program.MergeQueuePullRequestMergeBatchRunner
    real_stopped = runner.stopped

    def the_dead_batchs_merge_program_writes_its_reason_first(self, reason, *rest, **options):
        (case.outputs / STOP_FILE_NAME).write_text("pull request 9's merge program exited 3\n")
        return real_stopped(self, reason, *rest, **options)
    runner.stopped = the_dead_batchs_merge_program_writes_its_reason_first
    try:
        exit_code, output = case.run("merge-batch-start")
    finally:
        runner.stopped = real_stopped
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    check("a start that finds a dead batch keeps a stop file its merge program writes at the "
          "same moment, and quotes it in the stopped notice",
          exit_code == 0 and output.startswith("DIED MID-MERGE: ")
          and case.stop_text() == "pull request 9's merge program exited 3\n"
          and len(stopped) == 1 and "main is untested" in stopped[0]
          and "pull request 9's merge program exited 3" in stopped[0],
          f"{output}\n{case.stop_text()}\n{stopped}")

    case = Case(scratch, "dead-batch-merge-program-writes-between-create-and-write",
                [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 9, started 2026-11-25T10:00:00Z\n")
    stop_file = case.outputs / STOP_FILE_NAME
    real_fdopen = program.os.fdopen

    def the_merge_program_writes_once_the_stop_file_is_created(fd, *rest, **options):
        opened = os.fstat(fd)
        if stop_file.exists() and (opened.st_dev, opened.st_ino) == (
                stop_file.stat().st_dev, stop_file.stat().st_ino):
            program.merge_program.merge_queue_stopped(stop_file, 9, 3)
        return real_fdopen(fd, *rest, **options)
    program.os.fdopen = the_merge_program_writes_once_the_stop_file_is_created
    try:
        exit_code, output = case.run("merge-batch-start")
    finally:
        program.os.fdopen = real_fdopen
    check("dead-batch recovery and the merge program writing the stop file at the same moment "
          "keep both reasons in it",
          "pull request 9's merge program exited 3" in (case.stop_text() or "")
          and "main is untested" in (case.stop_text() or ""), f"{output}\n{case.stop_text()}")

    case = Case(scratch, "merge-only-batch-finds-the-lock-held", [approved(10, A)],
                {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 11, started 2026-11-25T10:00:00Z\n")
    with open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        exit_code, output = case.run("merge-batch-run-in-queue-order", "--merge-only", "10")
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    check("a merge batch started to merge a pull request first with --merge-only that finds "
          "merge-batch.lock held writes the stop file and a stopped notice saying the merge did "
          "not run, exits 1, and leaves the running batch's in-progress file",
          exit_code == 1 and "--merge-only" in (case.stop_text() or "")
          and len(stopped) == 1 and "did not run" in stopped[0] and case.merge_calls() == []
          and (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists(),
          f"{output}\n{case.stop_text()}\n{stopped}")

    case = Case(scratch, "run-directly-after-a-death", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 9, started 2026-11-25T10:00:00Z\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    check("merge-batch-run-in-queue-order run directly after a batch died mid-merge merges "
          "nothing and writes the stop file and a stopped notice",
          exit_code == 0 and case.merge_calls() == [] and "main is untested" in (case.stop_text() or "")
          and any(name.startswith("stopped-") for name in case.notices()), f"{output}\n{case.notices()}")

    case = Case(scratch, "run-directly-after-a-death-with-the-merge-programs-stop-file",
                [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
        "pull request 9, started 2026-11-25T10:00:00Z\n")
    (case.outputs / STOP_FILE_NAME).write_text("pull request 9's merge program exited 3\n")
    exit_code, output = case.run("merge-batch-run-in-queue-order")
    stopped = [text for name, text in case.notices().items() if name.startswith("stopped-")]
    check("a direct run after a batch died, with the merge program's stop file in place, keeps "
          "that stop file and quotes it with the in-progress file in one stopped notice",
          exit_code == 0 and case.stop_text() == "pull request 9's merge program exited 3\n"
          and len(stopped) == 1 and "main is untested" in stopped[0]
          and "pull request 9's merge program exited 3" in stopped[0]
          and case.merge_calls() == [], f"{case.stop_text()}\n{stopped}")

    case = Case(scratch, "start-while-a-healthy-batch-takes-the-lock", [approved(10, A)],
                {"10": pr(A)})
    real_flock = program.fcntl.flock
    real_popen = program.subprocess.Popen
    healthy_batch = []

    def a_healthy_batch_takes_the_lock_when_it_is_released(lock, operation):
        result = real_flock(lock, operation)
        if operation == fcntl.LOCK_UN and not healthy_batch:
            holder = open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a")
            real_flock(holder, fcntl.LOCK_EX)
            healthy_batch.append(holder)
            (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
                "pull request 10, started 2026-11-25T10:00:00Z\n")
        return result
    program.fcntl.flock = a_healthy_batch_takes_the_lock_when_it_is_released
    program.subprocess.Popen = lambda *arguments, **keywords: None
    try:
        exit_code, output = case.run("merge-batch-start")
    finally:
        program.fcntl.flock = real_flock
        program.subprocess.Popen = real_popen
        for holder in healthy_batch:
            holder.close()
    check("a start makes its dead-batch check while it holds merge-batch.lock, so a healthy batch "
          "that takes the lock and writes its in-progress file is not taken for a dead one",
          not output.startswith("DIED MID-MERGE") and case.stop_text() is None
          and case.notices() == {}, f"{output}\n{case.stop_text()}")

    case = Case(scratch, "resume-while-a-healthy-batch-takes-the-lock", [approved(10, A)],
                {"10": pr(A)})
    (case.outputs / STOP_FILE_NAME).write_text("stopped\n")
    real_flock = program.fcntl.flock
    real_popen = program.subprocess.Popen
    healthy_batch = []

    def a_healthy_batch_takes_the_lock_when_resume_releases_it(lock, operation):
        result = real_flock(lock, operation)
        if operation == fcntl.LOCK_UN and not healthy_batch:
            holder = open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a")
            real_flock(holder, fcntl.LOCK_EX)
            healthy_batch.append(holder)
            (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
                "pull request 10, started 2026-11-25T10:00:00Z\n")
        return result
    program.fcntl.flock = a_healthy_batch_takes_the_lock_when_resume_releases_it
    program.subprocess.Popen = lambda *arguments, **keywords: None
    try:
        exit_code, output = case.run("merge-batch-resume")
    finally:
        program.fcntl.flock = real_flock
        program.subprocess.Popen = real_popen
        for holder in healthy_batch:
            holder.close()
    check("resume removes the stop file and the in-progress file while it holds merge-batch.lock, "
          "so a healthy batch that takes the lock keeps its in-progress file",
          not healthy_batch or (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).exists(),
          f"{output}\n{healthy_batch}")
    check("resume makes no check outside merge-batch.lock that a batch could take the lock in",
          healthy_batch == [], output)

    case = Case(scratch, "loop-retakes-the-lock-after-another-batch-died", [approved(10, A)],
                {"10": pr(A), "11": pr(B)})
    real_flock = program.fcntl.flock
    released = []

    def another_batch_dies_while_the_lock_is_free(lock, operation):
        if operation == fcntl.LOCK_UN and not released:
            released.append(True)
            with open(case.queue, "a") as queue:
                queue.write(approved(11, B) + "\n")
            (case.batches / program.MERGE_IN_PROGRESS_FILE_NAME).write_text(
                "pull request 12, started 2026-11-25T10:00:00Z\n")
        return real_flock(lock, operation)
    program.fcntl.flock = another_batch_dies_while_the_lock_is_free
    try:
        exit_code, output = case.run("merge-batch-run-in-queue-order")
    finally:
        program.fcntl.flock = real_flock
    check("a merge batch that takes the lock back after another batch died mid-merge stops, "
          "and merges nothing more",
          [call[0] for call in case.merge_calls()] == ["10"]
          and "main is untested" in (case.stop_text() or ""), f"{case.merge_calls()}\n{output}")

    case = Case(scratch, "lock-held-and-stopped", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    (case.outputs / STOP_FILE_NAME).write_text("pull request 9's merge program exited 3\n")
    with open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        exit_code, output = case.run("merge-batch-start")
    check("a start while a merge batch holds the lock and the stop file exists says STOPPED, "
          "not ALREADY RUNNING",
          exit_code == 0 and output.startswith("STOPPED: ") and "exited 3" in output, output)

    case = Case(scratch, "lock-held", [approved(10, A)], {"10": pr(A)})
    case.batches.mkdir()
    with open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        start_code, start_output = case.run("merge-batch-start")
        run_code, run_output = case.run("merge-batch-run-in-queue-order")
        resume_code, resume_output = case.run("merge-batch-resume")
    check("while a merge batch holds the lock, a start says ALREADY RUNNING, a second batch "
          "exits 0 merging nothing, and resume is refused",
          start_code == 0 and start_output.startswith("ALREADY RUNNING")
          and run_code == 0 and case.merge_calls() == []
          and resume_code == 2 and resume_output.startswith("REFUSED: a merge batch is running"),
          f"{start_output}\n{run_output}\n{resume_output}")

    case = Case(scratch, "resume-merge-only-not-waiting", [approved(10, A)], {"10": pr(A)})
    (case.outputs / STOP_FILE_NAME).write_text("stopped\n")
    exit_code, output = case.run("merge-batch-resume", "--merge-only", "99")
    check("resume --merge-only naming a pull request that is not waiting is refused, and the "
          "stop file is left",
          exit_code == 2 and output.startswith("REFUSED: pull request 99 is not waiting")
          and case.stop_text() == "stopped\n", output)

    case = Case(scratch, "resume-merge-only-reads-the-queue-before-the-lock", [approved(10, A)],
                {"10": pr(A)})
    (case.outputs / STOP_FILE_NAME).write_text("stopped\n")
    real_queue_lines = program.MergeQueuePullRequestMergeBatchRunner.queue_lines
    lock_free_during_read = []

    def a_batch_tries_the_lock_while_resume_reads_the_queue(self):
        case.batches.mkdir(parents=True, exist_ok=True)
        with open(case.batches / program.MERGE_BATCH_LOCK_FILE_NAME, "a") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(other, fcntl.LOCK_UN)
                lock_free_during_read.append(True)
            except BlockingIOError:
                lock_free_during_read.append(False)
        return real_queue_lines(self)
    program.MergeQueuePullRequestMergeBatchRunner.queue_lines = \
        a_batch_tries_the_lock_while_resume_reads_the_queue
    try:
        exit_code, output = case.run("merge-batch-resume", "--merge-only", "99")
    finally:
        program.MergeQueuePullRequestMergeBatchRunner.queue_lines = real_queue_lines
    check("resume --merge-only reads the queue file before it takes merge-batch.lock, so a merge "
          "batch arriving then is not sent away ALREADY RUNNING by a resume that is refused",
          exit_code == 2 and lock_free_during_read and all(lock_free_during_read),
          f"{output}\n{lock_free_during_read}")

    case = Case(scratch, "start-cannot-start", [approved(10, A)], {"10": pr(A)})
    real_popen = program.subprocess.Popen

    def popen_fails(*arguments, **keywords):
        raise OSError("[Errno 12] Cannot allocate memory")
    program.subprocess.Popen = popen_fails
    try:
        exit_code, output = case.run("merge-batch-start")
    finally:
        program.subprocess.Popen = real_popen
    check("a merge batch that cannot be started is NOT STARTED, exit 1",
          exit_code == 1 and output.startswith("NOT STARTED: ") and "Cannot allocate" in output,
          output)

    case = Case(scratch, "start-for-real", [approved(10, A)], {"10": pr(A)})
    (case.outputs / STOP_FILE_NAME).write_text("stopped\n")
    saved = dict(os.environ)
    os.environ.update(case.environment)
    try:
        exit_code, output = case.run("merge-batch-resume")
        log = case.batches / program.MERGE_BATCH_LOG_FILE_NAME
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and "DONE" not in (log.read_text() if log.exists()
                                                             else ""):
            time.sleep(0.2)
    finally:
        os.environ.clear()
        os.environ.update(saved)
    check("resume removes the stop file and starts a merge batch in the background, which "
          "merges and logs DONE",
          exit_code == 0 and output.startswith("STARTED: ") and case.stop_text() is None
          and "MERGED 10" in case.queue_text() and "DONE" in log.read_text(),
          f"{output}\n{log.read_text() if log.exists() else ''}")

    for name, exit_code_left in (("resume-merge-only-after-a-dead-batch-left-a-failed-run", 3),
                                 ("resume-merge-only-after-a-dead-batch-left-a-killed-run", None)):
        case = Case(scratch, name, [approved(10, A)], {"10": pr(A)})
        (case.outputs / STOP_FILE_NAME).write_text("stopped\n")
        records = case.outputs / program.merge_program.AFTER_MERGE_TEST_RUNS_IN_BACKGROUND_RECORDS_DIRECTORY_NAME
        records.mkdir()
        (records / "1-pr9.out").write_text("SUMMARY: 1 failed\n")
        (records / "1-pr9.json").write_text(json.dumps(
            {"pull_request": 9, "merge_commit": "9" * 40, "process_id": 1,
             "output_file": str(records / "1-pr9.out"),
             **({} if exit_code_left is None else {"exit_code": exit_code_left})}))
        saved = dict(os.environ)
        os.environ.update(case.environment)
        try:
            exit_code, output = case.run("merge-batch-resume", "--merge-only", "10")
            log = case.batches / program.MERGE_BATCH_LOG_FILE_NAME
            deadline = time.monotonic() + 60
            # The log already holds the STOPPED line resume writes for the run it handles.
            while time.monotonic() < deadline and not any(
                    word in (log.read_text() if log.exists() else "")
                    for word in ("DONE", "STOPPED pull request 10")):
                time.sleep(0.2)
        finally:
            os.environ.clear()
            os.environ.update(saved)
        check(f"{name}: resume --merge-only first handles the run a dead merge batch left, with "
              f"a STOPPED notice naming it, so the merge program, which merges nothing while "
              f"such a record is not handled, is free to merge the fix",
              exit_code == 0 and "\nHANDLED: pull request 9: " in output
              and "STARTED: " in output and case.stop_text() is None
              and case.records_left() == []
              and any("pull request 9: " in text for name_, text in case.notices().items()
                      if name_.startswith("stopped-"))
              and "MERGED 10" in case.queue_text() and "DONE" in log.read_text(),
              f"{output}\n{case.records_left()}\n{log.read_text() if log.exists() else ''}")

    case = Case(scratch, "list-waiting", [approved(10, A), approved(11, B, hold="HOLD-x ")],
                {"10": pr(A), "11": pr(B)})
    exit_code, output = case.run("merge-batch-list-waiting")
    check("merge-batch-list-waiting prints each waiting pull request, and merges nothing",
          exit_code == 0 and output.startswith("10 OPEN base main queued aaaaaaaaaaaa")
          and "11 " not in output and case.merge_calls() == [], output)

    case = Case(scratch, "queue-unreadable", [], {})
    case.queue.unlink()
    exit_code, output = case.run("merge-batch-list-waiting")
    check("a merge queue file that cannot be read is FAILED, exit 1",
          exit_code == 1 and output.startswith("FAILED: "), output)


def follow_up_program_subcommand_name_cases():
    # Every other case fakes the follow-up program, so only the real program's argparse can catch a renamed subcommand.
    # A name that is only a substring of the help text, such as one cut short, still passes a text search, so argparse
    # must accept the exact name: an unknown subcommand exits 2 with "invalid choice", and --help after it contacts no GitHub.
    completed = subprocess.run(
        [sys.executable, str(program.FOLLOW_UP_PROGRAM), "1",
         program.TICK_BOXES_THE_MERGED_PULL_REQUEST_FOLLOWS_UP_CLOSE_DONE_ISSUES_AND_FILE_ITS_FIX_LATER_FINDINGS_ISSUE_SUBCOMMAND,
         "--help"],
        capture_output=True, text=True)
    check("the real follow-up program's argparse accepts the exact subcommand the merge batch runs",
          completed.returncode == 0, completed.stdout[-500:] + completed.stderr)


def waiting_with_places_cases(scratch):
    queue_file = scratch / "waiting-with-places-queue"
    queue_file.write_text("")
    runner = program.MergeQueuePullRequestMergeBatchRunner(program.parse_arguments(
        ["--merge-queue-file", str(queue_file), "merge-batch-list-waiting"]))
    lines = [approved(1, "a" * 40), approved(2, "b" * 40), approved(2, "b" * 40, hold="HOLD-conflict "),
             approved(3, "c" * 40), approved(1, "a" * 40)]
    found = runner.waiting_with_places(lines)
    check("waiting_with_places gives each waiting line with the place last_line gives, in "
          "waiting's order, leaving out a held one",
          [line.string for line, _ in found] == [line.string for line in runner.waiting(lines)]
          and [place for _, place in found]
          == [runner.last_line(lines, int(line["pr"]))[0] for line, _ in found]
          and [int(line["pr"]) for line, _ in found] == [3, 1],
          repr([(line.string, place) for line, place in found]))


def main():
    scratch = Path(tempfile.mkdtemp(prefix="merge-queue-test-")).resolve()
    # Cases whose fake GitHub reports a merged head run the real prose-only check. On this
    # empty repository, with no origin, it fails and counts the line as code, as it would on
    # the checkout, without git reading the checkout's objects or fetching from GitHub.
    empty_repository = scratch / "classification-checkout-with-no-commits"
    subprocess.run(["git", "init", "-q", str(empty_repository)], check=True)
    program.REPOSITORY_ROOT = empty_repository
    try:
        merging_cases(scratch)
        merge_order_cases(scratch)
        stopping_cases(scratch)
        one_directory_alone_cases(scratch)
        next_merge_decision_cases(scratch)
        after_merge_test_run_in_background_cases(scratch)
        starting_cases(scratch)
        follow_up_program_subcommand_name_cases()
        waiting_with_places_cases(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if failures:
        print(f"\n{len(failures)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
