#!/usr/bin/env python3
"""The opening an Agent call's or background Bash call's description starts with, naming the tasks
and approval-walk items that work is for: one or more of `task #<digits>` and `walk item <digits>`, the item
number optionally followed by `.<digits>` parts, joined by `, `, or else `none`; then `: `. Examples:
`task #482: build the task-list program`, `task #482, walk item 21.2: ...`, `none: ...`.

Not a program to run: the idle sweep and the PreToolUse hook that refuses a description with no
such opening both read the opening here, so both hold one grammar.
"""
import re

_NAMED = r"(?:task #\d+|walk item \d+(?:\.\d+)*)"
_OPENING = re.compile(rf"(?:none|{_NAMED}(?:, {_NAMED})*): ")
_ONE_NAMED = re.compile(r"task #(\d+)|walk item (\d+(?:\.\d+)*)")


def description_prefix_naming_task_ids_and_approval_walk_item_numbers_parse(description):
    """(task ids, walk item numbers), each a list of strings in the order named, both empty for
    `none: `; None when the description, or a value that is not a string, has no such opening."""
    if not isinstance(description, str):
        return None
    opening = _OPENING.match(description)
    if not opening:
        return None
    tasks, walk_items = [], []
    for task, walk_item in _ONE_NAMED.findall(opening.group()):
        (tasks if task else walk_items).append(task or walk_item)
    return tasks, walk_items
