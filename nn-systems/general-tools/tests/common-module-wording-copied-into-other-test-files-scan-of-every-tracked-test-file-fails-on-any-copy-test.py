#!/usr/bin/env python3
"""Fails while a test file keeps its own copy of wording that one of WORDING_MODULES holds.

Each test file other than a module's own test gets the module's wording by calling the module, so a change to the
wording fails one suite. This suite reads every tracked test file, so it is kept apart from each module's own test:
a change to any test file then selects only this small suite.

Run: python3 nn-systems/general-tools/tests/common-module-wording-copied-into-other-test-files-scan-of-every-tracked-test-file-fails-on-any-copy-test.py
Prints one line per module and exits non-zero if any module's wording is copied.
"""

import importlib.util
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
WORDING_MODULES = (
    "nn-systems/cold-read/cold_read_cell__common.py",
    "nn-systems/general-tools/failed_command_tool_message_to_agent_rerun_once_then_stop_and_report_lines__common.py",
    "nn-systems/general-tools/shell_command_tree_sitter_bash_reader__common.py",
    "nn-systems/general-tools/tmux_target_or_server_does_not_exist_error_pattern__common.py",
    "scripts/design-to-main/design_to_main_state_tables__common.py",
)

_finder_spec = importlib.util.spec_from_file_location(
    "common_module_wording_copied_into_other_test_files_finder__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools" / "common_module_wording_copied_into_other_test_files_finder__common.py")
finder = importlib.util.module_from_spec(_finder_spec)
_finder_spec.loader.exec_module(finder)

failures = 0
for module in WORDING_MODULES:
    copies = finder.common_module_wording_copies_in_other_test_files_find(REPOSITORY_ROOT / module, REPOSITORY_ROOT)
    if copies:
        failures += 1
        print(f"FAIL  {module}: another test file keeps its own copy of its wording:")
        for copy in copies:
            print(f"      {finder.common_module_wording_copy_in_other_test_file_report_line_build(copy)}")
    else:
        print(f"PASS  {module}: no other test file keeps its own copy of its wording")

print(f"{failures} failure(s)" if failures else "all cases pass")
sys.exit(1 if failures else 0)
