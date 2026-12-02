#!/usr/bin/env python3
"""The rule IDs of the Claude Code hooks .claude/settings.json registers.

Each message a registered hook prints for a rule, a refusal, a warning or a
reminder, starts with that rule's ID, written `[rule <id>]` and followed by one
space, where <id> is lowercase words joined by hyphens. A message that says the
hook failed, or could not check and let the act through, carries no ID, so a
check that never ran is never counted as the rule firing.

The ID is written whole, as literal text, at the start of the message's text in
the hook's own source, so a search for the ID finds the rule.

scripts/registered-hook-rule-messages-start-with-unique-rule-id-test.py and
nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py
load this file with importlib.util.spec_from_file_location, because Python
cannot import a hyphenated file name by name.
"""

import importlib.util
import json
import os
import posixpath
import re
import shlex
from pathlib import Path

# The dispatcher's own constant, which this module cannot read before deciding whether to load it.
# scripts/md-drift-lint-test.py fails when .claude/settings.json no longer registers this path.
_BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH = ".claude/guard-hooks/bash-guard-hooks-dispatcher.py"
_bash_guard_hooks_dispatcher = None


def bash_guard_hooks_dispatcher():
    """The Bash guard hooks dispatcher module, loaded on first use: a test's copy of a program that imports this
    module may have no dispatcher beside it."""
    global _bash_guard_hooks_dispatcher
    if _bash_guard_hooks_dispatcher is None:
        specification = importlib.util.spec_from_file_location(
            "bash_guard_hooks_dispatcher",
            Path(__file__).resolve().parents[2] / _BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH)
        module = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(module)
        _bash_guard_hooks_dispatcher = module
    return _bash_guard_hooks_dispatcher


RULE_ID_WORDS = r"[a-z0-9]+(?:-[a-z0-9]+)*"
RULE_ID_PATTERN = re.compile(r"\[rule (" + RULE_ID_WORDS + r")\]")
RULE_ID_OPENING_PATTERN = re.compile(r"\[rule (" + RULE_ID_WORDS + r")\] ")
# A `\[rule` is a regular expression that matches an ID, not an ID.
RULE_ID_LIKE_PATTERN = re.compile(r"(?<!\\)\[rule\b[^\]\n]*\]?")
# A command's words as the shell reads them: "$CLAUDE_PROJECT_DIR"/x.py, "$CLAUDE_PROJECT_DIR/x.py" and
# "$CLAUDE_PROJECT_DIR"/'x.py' are all this prefix and x.py.
CLAUDE_PROJECT_DIRECTORY_PREFIX_AFTER_SHELL_QUOTING = "$CLAUDE_PROJECT_DIR/"


def __getattr__(name):
    # Computed on first use, so that importing this module does not load the dispatcher.
    if name == "CLAUDE_CODE_HOOK_REGISTERING_CONFIG_FILE_PATHS":
        return (".claude/settings.json",
                bash_guard_hooks_dispatcher().BASH_GUARD_HOOKS_DISPATCHER_GUARD_LIST_REPOSITORY_PATH)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _hook_command_repository_path(command):
    # The first word under the project directory is the file the interpreter runs; the words after it, under the
    # project directory or not, are its arguments.
    for word in shlex.split(command):
        if word.startswith(CLAUDE_PROJECT_DIRECTORY_PREFIX_AFTER_SHELL_QUOTING):
            return word[len(CLAUDE_PROJECT_DIRECTORY_PREFIX_AFTER_SHELL_QUOTING):]
    return None


def _guard_path_repository_relative(path, repository_root):
    # The dispatcher runs a relative path from the repository root and an absolute one as it is. A spelling with
    # ./ or .. is equated with its normal form only when it opens that file: scripts/a.py/../b.py does not.
    if os.path.isabs(path):
        try:
            relative = Path(path).resolve().relative_to(Path(repository_root).resolve()).as_posix()
        except ValueError:
            return path
        return relative if os.path.isfile(path) else path
    normal = posixpath.normpath(path)
    if normal == path or os.path.isfile(os.path.join(repository_root, path)):
        return normal
    return path


def _hook_command_paths_by_hook_event_and_dispatcher_guards(settings, repository_root):
    """({hook event: [path, ...]}, [guard path, ...]): each event's hook command files, each once, in order, and,
    when some event runs the Bash guard hooks dispatcher, the guards its guard list names; otherwise no guards."""
    paths = {}
    for event, event_matchers in settings.get("hooks", {}).items():
        event_paths = paths.setdefault(event, [])
        for matcher in event_matchers:
            for hook in matcher.get("hooks", []):
                path = _hook_command_repository_path(hook.get("command", ""))
                if path is not None and path not in event_paths:
                    event_paths.append(path)
    if not any(_BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH in event_paths for event_paths in paths.values()):
        return paths, []
    dispatcher = bash_guard_hooks_dispatcher()
    list_path = Path(repository_root) / dispatcher.BASH_GUARD_HOOKS_DISPATCHER_GUARD_LIST_REPOSITORY_PATH
    guards = []
    for guard_path, _ in dispatcher.bash_guard_hooks_dispatcher_guard_list_read(list_path):
        guard_path = _guard_path_repository_relative(guard_path, repository_root)
        if guard_path not in guards:
            guards.append(guard_path)
    return paths, guards


def registered_hook_paths_by_hook_event(settings, repository_root):
    """{hook event: [path, ...]} for the parsed settings file of the checkout at repository_root: the file each of
    an event's hook commands runs from under the project directory, of any kind, each once, in order, with the Bash
    guard hooks dispatcher's guards added to each event that runs the dispatcher. Every path is repository-relative,
    except a guard path outside the checkout.

    Raises BashGuardHooksDispatcherGuardListUnreadable when the dispatcher is registered and its guard list is one
    the dispatcher refuses.
    """
    paths, guards = _hook_command_paths_by_hook_event_and_dispatcher_guards(settings, repository_root)
    for event_paths in paths.values():
        if _BASH_GUARD_HOOKS_DISPATCHER_REPOSITORY_PATH in event_paths:
            event_paths.extend(path for path in guards if path not in event_paths)
    return paths


def registered_hook_paths(settings_path):
    """The paths of the Python hook files the settings file registers, each once: each hook command's .py file,
    in the order of the settings' events, then every guard the Bash guard hooks dispatcher runs, whatever its
    name ends with.

    Raises BashGuardHooksDispatcherGuardListUnreadable when the Bash guard hooks dispatcher is registered and its
    guard list is one the dispatcher refuses.
    """
    settings = json.loads(Path(settings_path).read_text(encoding="utf-8"))
    by_event, guards = _hook_command_paths_by_hook_event_and_dispatcher_guards(
        settings, Path(settings_path).resolve().parents[1])
    paths = []
    for path in (path for event_paths in by_event.values() for path in event_paths if path.endswith(".py")):
        if path not in paths:
            paths.append(path)
    paths.extend(path for path in guards if path not in paths)
    return paths


def rule_id_at_message_start(text):
    """The rule ID a message's text starts with, or None."""
    match = RULE_ID_OPENING_PATTERN.match(text)
    return match.group(1) if match else None


def rule_ids_in_source(source):
    """{rule ID: [line, ...]} for every `[rule <id>]` written in the source, lines counted from 1."""
    found = {}
    for line_number, line in enumerate(source.splitlines(), start=1):
        for match in RULE_ID_PATTERN.finditer(line):
            found.setdefault(match.group(1), []).append(line_number)
    return found


def malformed_rule_ids_in_source(source):
    """(line, text) for each `[rule` written in the source that is not a well-formed `[rule <id>]`."""
    malformed = []
    for line_number, line in enumerate(source.splitlines(), start=1):
        for match in RULE_ID_LIKE_PATTERN.finditer(line):
            if not RULE_ID_PATTERN.fullmatch(match.group(0)):
                malformed.append((line_number, match.group(0)))
    return malformed

