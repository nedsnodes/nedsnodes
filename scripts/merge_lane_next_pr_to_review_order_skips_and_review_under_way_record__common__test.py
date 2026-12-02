#!/usr/bin/env python3
"""Tests for merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common.py.

Run: python3 scripts/merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common__test.py
Prints one line per case and exits non-zero if any case fails."""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common",
    Path(__file__).resolve().with_name(
        "merge_lane_next_pr_to_review_order_skips_and_review_under_way_record__common.py"))
next_review = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(next_review)

failures = []


def check(case_name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {case_name}" + ("" if condition else f": {detail}"))
    if not condition:
        failures.append(case_name)


def waiting(number, ready_at="2026-12-01T00:00:00Z", base="main"):
    return {"number": number, "ready_at": ready_at, "base_branch": base}


def choose(pull_requests, fix_round=(), high=(), conflicts=(), refused=None):
    asked = []

    def content_refusal_reason(number):
        asked.append(number)
        return (refused or {}).get(number)

    number, skipped = next_review.next_pull_request_to_review(
        pull_requests, set(fix_round), set(high), set(conflicts), content_refusal_reason)
    return number, skipped, asked


older, newer = "2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z"
check("within a level, the pull request first marked ready earliest goes first",
      choose([waiting(5, newer), waiting(9, older)])[0] == 9)
check("on the same time marked ready, the lower number goes first",
      choose([waiting(9, older), waiting(5, older)])[0] == 5)
check("a high-priority pull request goes before an older one that is not",
      choose([waiting(5, older), waiting(9, newer)], high={9})[0] == 9)
check("a fix-round goes before an older high-priority one",
      choose([waiting(5, older), waiting(9, newer)], fix_round={9}, high={5})[0] == 9)
number, skipped, asked = choose([waiting(5, older, base="branch-4"), waiting(6, older), waiting(7, newer)],
                                conflicts={6})
check("a stacked pull request and one conflicting with main are skipped, each with its reason, and the plan is "
      "asked about neither",
      number == 7 and [entry[0] for entry in skipped] == [5, 6] and "branch-4" in skipped[0][1]
      and "conflicts with main" in skipped[1][1] and asked == [7], (number, skipped, asked))
number, skipped, asked = choose([waiting(5, older), waiting(6, newer), waiting(7, newer)], refused={5: "rule 4"})
check("a pull request the plan refuses for its content is skipped, and the plan is asked only until one is not "
      "refused",
      number == 6 and skipped == [(5, "scripts/pull-request-review-plan.py refuses it: rule 4")] and asked == [5, 6],
      (number, skipped, asked))
check("with nothing left after the skips, no pull request is named",
      choose([waiting(5, base="branch-4")])[0] is None and choose([])[0] is None)

check("the NEXT: line names the pull request, or none",
      next_review.next_line(5221) == "NEXT: PR #5221" and next_review.next_line(None) == "NEXT: none")
check("the NEXT: line is read back from the list program's output",
      next_review.next_pull_request_to_review_number_parsed_from_merge_lane_review_assignments_list_output("a\nPR #1 SKIPPED: x\nNEXT: PR #5221\n") == 5221
      and next_review.next_pull_request_to_review_number_parsed_from_merge_lane_review_assignments_list_output("NEXT: none\n") is None)
try:
    next_review.next_pull_request_to_review_number_parsed_from_merge_lane_review_assignments_list_output("merge-lane-1: 0 open pull request(s)\n")
    check("output with no NEXT: line raises ValueError", False)
except ValueError:
    check("output with no NEXT: line raises ValueError", True)

with tempfile.TemporaryDirectory() as scratch:
    path = next_review.review_under_way_record_path(Path(scratch) / "assignments.txt", "merge-lane-1")
    check("the record lies beside the assignment file, named for the lane",
          path == Path(scratch) / "merge-lane-review-under-way-merge-lane-1.json", path)
    check("no record reads as None", next_review.review_under_way_record_read(path) is None)
    next_review.review_under_way_record_write(path, 5, "a" * 40, "2026-12-02T10:00:00Z")
    next_review.review_under_way_record_write(path, 5, "b" * 40, "2026-12-02T11:00:00Z")
    record = next_review.review_under_way_record_read(path)
    check("planning the same pull request again keeps the first time planned and the newest nn-head-commit",
          record == {"pull_request": 5, "head": "b" * 40, "planned_at": "2026-12-02T10:00:00Z"}, record)
    next_review.review_under_way_record_write(path, 6, "c" * 40, "2026-12-02T12:00:00Z")
    check("planning another pull request starts a new record",
          next_review.review_under_way_record_read(path)["planned_at"] == "2026-12-02T12:00:00Z")
    path.write_text("not json", encoding="utf-8")
    next_review.review_under_way_record_write(path, 7, "d" * 40, "2026-12-02T13:00:00Z")
    check("a record that cannot be read is replaced when a review is planned",
          next_review.review_under_way_record_read(path) == {
              "pull_request": 7, "head": "d" * 40, "planned_at": "2026-12-02T13:00:00Z"})
    for text in ("not json",json.dumps({"pull_request": "5", "head": "a", "planned_at": "t"})):
        path.write_text(text, encoding="utf-8")
        try:
            next_review.review_under_way_record_read(path)
            check(f"a record holding {text!r} raises ReviewUnderWayRecordUnreadable", False)
        except next_review.ReviewUnderWayRecordUnreadable as error:
            check(f"a record holding {text!r} raises ReviewUnderWayRecordUnreadable, naming the file",
                  str(path) in str(error), error)

sys.exit(1 if failures else 0)
