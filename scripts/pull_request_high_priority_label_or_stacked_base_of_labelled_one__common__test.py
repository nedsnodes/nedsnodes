#!/usr/bin/env python3
"""Tests for pull_request_high_priority_label_or_stacked_base_of_labelled_one__common.py.

Run: python3 scripts/pull_request_high_priority_label_or_stacked_base_of_labelled_one__common__test.py
Prints one line per case and exits non-zero if any case fails."""

import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "pull_request_high_priority_label_or_stacked_base_of_labelled_one__common",
    Path(__file__).resolve().with_name("pull_request_high_priority_label_or_stacked_base_of_labelled_one__common.py"))
high_priority = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(high_priority)

failures = []


def check(case_name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {case_name}" + ("" if condition else f": {detail}"))
    if not condition:
        failures.append(case_name)


def pull_request(number, base="main", labels=()):
    return {"number": number, "labels": set(labels), "base_branch": base, "head_branch": f"branch-{number}"}


def numbers(*pull_requests):
    return high_priority.high_priority_pull_request_numbers(pull_requests)


check("a labelled pull request counts, an unlabelled one does not",
      numbers(pull_request(1, labels=["high-priority"]), pull_request(2, labels=["other"])) == {1})
check("each pull request a labelled one is stacked on counts, through every level of the stack",
      numbers(pull_request(1), pull_request(2, base="branch-1"),
              pull_request(3, base="branch-2", labels=["high-priority"])) == {1, 2, 3})
check("a pull request stacked on a labelled one does not count",
      numbers(pull_request(1, labels=["high-priority"]), pull_request(2, base="branch-1")) == {1})
check("the walk stops at a base branch that no open pull request has as its head branch",
      numbers(pull_request(3, base="gone", labels=["high-priority"]), pull_request(4)) == {3})
two_below = [pull_request(1), dict(pull_request(2), head_branch="branch-1"),
             pull_request(3, base="branch-1", labels=["high-priority"])]
check("the walk stops at a base branch that more than one open pull request has as its head branch",
      high_priority.high_priority_pull_request_numbers(two_below) == {3})
cycle = [dict(pull_request(1, base="branch-2"), labels={"high-priority"}), pull_request(2, base="branch-1")]
check("a cycle of base branches ends the walk",
      high_priority.high_priority_pull_request_numbers(cycle) == {1, 2})

sys.exit(1 if failures else 0)
