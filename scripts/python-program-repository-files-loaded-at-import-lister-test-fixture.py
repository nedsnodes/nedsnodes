#!/usr/bin/env python3
"""Lists the repository's Python files a program reads when it is loaded.

Not a test file: a suite that copies a program, such as scripts/run-all-test-suites.py, into a
scratch repository loads this and copies what it lists, so a module the program comes to load
is copied without the suite listing it. Its name ends `-test-fixture.py` so the runner does not
run it as a suite.

Only files read while the program loads are listed; a module a function loads later, when it
is called, is not.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# Runs in a fresh interpreter, because an audit hook cannot be removed once added.
_LISTER = r"""
import importlib.util, json, os, sys
from pathlib import Path
root, program = Path(sys.argv[1]), sys.argv[2]
read = []
def hook(event, arguments):
    if event != "open" or not arguments or not isinstance(arguments[0], (str, bytes)):
        return
    path = Path(arguments[0].decode() if isinstance(arguments[0], bytes) else arguments[0])
    # A relative path is opened from the current directory, which a module may have changed.
    path = (Path(os.getcwd()) / path).resolve()
    if path.suffix == ".py" and root in path.parents:
        relative = path.relative_to(root).as_posix()
        if relative not in read:
            read.append(relative)
sys.addaudithook(hook)
specification = importlib.util.spec_from_file_location("program_being_listed", root / program)
module = importlib.util.module_from_spec(specification)
specification.loader.exec_module(module)
# The open event comes before the file is opened, so an optional file probed for and missing
# was recorded too.
read = [relative for relative in read if (root / relative).is_file()]
sys.stdout.write("\nPYTHON-FILES-READ " + json.dumps(read) + "\n")
"""
_RESULT_MARKER = "PYTHON-FILES-READ "


def list_python_program_repository_files_loaded_at_import(repository_root, program_relative_path):
    """The repository-relative paths of the Python files loading the program reads, itself first."""
    repository_root = Path(repository_root).resolve()
    with tempfile.TemporaryDirectory(prefix="python-files-read-at-load-") as empty_cache:
        # A compiled copy in __pycache__ is read instead of the .py file it was compiled from,
        # so the cache is pointed at an empty directory to make every module's source be read.
        completed = subprocess.run(
            [sys.executable, "-B", "-X", f"pycache_prefix={empty_cache}", "-c", _LISTER,
             str(repository_root), str(program_relative_path)],
            cwd=repository_root, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, check=False)
    results = [line for line in completed.stdout.splitlines() if line.startswith(_RESULT_MARKER)]
    if completed.returncode != 0 or not results:
        raise RuntimeError(
            f"FAILED: importing {program_relative_path} in a new Python process exited "
            f"{completed.returncode}, so the modules it imports could not be listed, and this "
            f"suite cannot copy them into its scratch repository.\n"
            f"Fix the error in the output below, in {program_relative_path} or a module it "
            f"imports, then run this suite again: python3 {sys.argv[0]}\n"
            f"{completed.stderr}{completed.stdout}")
    return json.loads(results[-1][len(_RESULT_MARKER):])
