#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common.py.

Run: python3 nn-systems/general-tools/tests/claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common__test.py
Prints one line per case and exits non-zero if any case fails.
"""

import importlib.util
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools"
    / "claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse__common.py")
module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(module)
named = module.claude_code_subagent_or_background_command_description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse

failures = 0
CASES = [
    ("one task", "task #482: build the task-list program", (["482"], [])),
    ("one walk item", "walk item 27: build Part 2", ([], ["27"])),
    ("a dotted walk item", "walk item 21.2: build it", ([], ["21.2"])),
    ("a comma-joined pair of tasks", "task #482, task #570: both", (["482", "570"], [])),
    ("a task and a walk item joined", "walk item 3, task #9: x", (["9"], ["3"])),
    ("none", "none: tidy the scratchpad", ([], [])),
    ("no opening", "Run the idle-sweep test suites", None),
    ("an opening missing its colon and space", "task #482 build it", None),
    ("a colon with no space after it", "task #482:build it", None),
    ("an opening not at the start", "build task #482: it", None),
    ("a task with no number", "task #: x", None),
    ("a join with no space", "task #1,task #2: x", None),
    ("a walk item ending in a dot", "walk item 21.: x", None),
    ("an empty description", "", None),
    ("a description that is not a string", None, None),
]
for name, description, expected in CASES:
    got = named(description)
    if got == expected:
        print(f"PASS  {name}")
    else:
        failures += 1
        print(f"FAIL  {name}: {description!r} gave {got!r}, expected {expected!r}")

if failures:
    print(f"{failures} case(s) failed")
    sys.exit(1)
print("all cases passed")
