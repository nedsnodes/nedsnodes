#!/usr/bin/env python3
"""Tests for nn-systems/skills/walk-me-through/walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py,
calling its functions directly rather than through the programs that load it.

prose_lines() with approval_walk_item_last_recommendation_text_from_item_lines(): the recommendation an item's
reader sees, when an HTML comment the browser hides holds `Recommendation:`, alone or inside another HTML block,
before or after the shown one; and prose_lines() keeping one line for each line of the text.

Run: python3 nn-systems/skills/walk-me-through/tests/walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common__test.py   (exit 0 = all passed)
"""

import importlib.util
import pathlib
import sys

FINDER = (pathlib.Path(__file__).resolve().parents[1]
          / "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py")

spec = importlib.util.spec_from_file_location("walk_me_through_item_finder_common", FINDER)
finder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finder)

failures = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("      " + detail)


# (case, item text, the recommendation the item's reader sees)
HIDDEN_COMMENT_RECOMMENDATION_CASES = [
    ("a hidden comment inside a <div>, then a shown recommendation",
     "<div>\n<!-- Recommendation: hidden -->\n</div>\n\nRecommendation: shown.\n", "shown"),
    ("a hidden comment alone, then a shown recommendation",
     "<!-- Recommendation: hidden -->\n\nRecommendation: shown.\n", "shown"),
    ("a shown recommendation, then a hidden comment inside a <div>",
     "Recommendation: shown.\n\n<div>\n<!-- Recommendation: hidden -->\n</div>\n", "shown"),
    ("only a hidden comment inside a <div>",
     "<div>\n<!-- Recommendation: hidden -->\n</div>\n", None),
]

parser = finder.markdown_parser()
for case, text, seen in HIDDEN_COMMENT_RECOMMENDATION_CASES:
    lines = finder.prose_lines(text, parser)
    found = finder.approval_walk_item_last_recommendation_text_from_item_lines(lines)
    check(f"{case}: the recommendation read is {seen!r}, as the item's reader sees it",
          found == seen, f"read {found!r}")
    check(f"{case}: prose_lines() keeps one line for each line of the text",
          len(lines) == len(text.split("\n")), f"{len(lines)} lines for {len(text.split(chr(10)))}")

print()
print("all cases passed" if not failures else f"{len(failures)} case(s) failed")
sys.exit(1 if failures else 0)
