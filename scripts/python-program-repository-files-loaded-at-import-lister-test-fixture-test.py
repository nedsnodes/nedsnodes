#!/usr/bin/env python3
"""Tests scripts/python-program-repository-files-loaded-at-import-lister-test-fixture.py, which lists
the repository's Python files a program reads when it is loaded, so a suite that copies the
test runner copies every module the runner comes to load."""

import importlib.util
import os
import py_compile
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_specification = importlib.util.spec_from_file_location(
    "python_program_repository_files_loaded_at_import_lister_test_fixture",
    REPO_ROOT / "scripts" / "python-program-repository-files-loaded-at-import-lister-test-fixture.py")
lister = importlib.util.module_from_spec(_specification)
_specification.loader.exec_module(lister)
_verdict_specification = importlib.util.spec_from_file_location(
    "nn_test_suite_verdict_line_print_and_exit__common",
    REPO_ROOT / "nn-systems" / "general-tools" / "nn_test_suite_verdict_line_print_and_exit__common.py")
verdict = importlib.util.module_from_spec(_verdict_specification)
_verdict_specification.loader.exec_module(verdict)

passed = []
failed = []


def check(name, condition, detail=""):
    if condition:
        print(f"PASS  {name}")
        passed.append(name)
    else:
        print(f"FAIL  {name}: {detail}")
        failed.append(name)


LOADS_BY_PATH = '''
import importlib.util
from pathlib import Path
def load(relative):
    specification = importlib.util.spec_from_file_location(
        relative.replace("/", "_").replace("-", "_")[:-3], Path(__file__).resolve().parent / relative)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module
'''


def scratch_repository(root):
    """A program that loads one module by path, which loads another; a third is loaded only by a
    function; a fourth is never loaded."""
    (root / "lib").mkdir()
    (root / "program.py").write_text(
        LOADS_BY_PATH + 'first = load("lib/first-common.py")\n'
        'def later():\n    return load("lib/loaded-when-called-common.py")\n'
        'if __name__ == "__main__":\n    raise SystemExit("not run as a program")\n')
    (root / "lib" / "first-common.py").write_text(LOADS_BY_PATH + 'second = load("second-common.py")\n')
    (root / "lib" / "second-common.py").write_text("VALUE = 2\n")
    (root / "lib" / "loaded-when-called-common.py").write_text("VALUE = 3\n")
    (root / "lib" / "never-loaded-common.py").write_text("VALUE = 4\n")


with tempfile.TemporaryDirectory(prefix="files-read-at-load-test-") as temporary:
    root = Path(temporary).resolve()
    scratch_repository(root)
    listed = lister.list_python_program_repository_files_loaded_at_import(root, "program.py")
    check("the program comes first, then each module it loads, a module's own loads included",
          listed == ["program.py", "lib/first-common.py", "lib/second-common.py"], listed)

    # A suite that has run before leaves compiled copies, which Python reads in place of the source.
    for relative in ("program.py", "lib/first-common.py", "lib/second-common.py"):
        source = root / relative
        py_compile.compile(str(source), cfile=str(
            importlib.util.cache_from_source(str(source))), doraise=True)
    listed = lister.list_python_program_repository_files_loaded_at_import(root, "program.py")
    check("a module whose compiled copy is in __pycache__ is still listed",
          listed == ["program.py", "lib/first-common.py", "lib/second-common.py"], listed)

    (root / "lib" / "second-common.py").write_text("raise ValueError('broken on purpose')\n")
    try:
        lister.list_python_program_repository_files_loaded_at_import(root, "program.py")
        check("a program that fails to load is reported", False, "no error was raised")
    except RuntimeError as error:
        check("a program that fails to load is reported, with the error to fix",
              str(error).startswith("FAILED: importing program.py in a new Python process exited 1")
              and "broken on purpose" in str(error), str(error))

with tempfile.TemporaryDirectory(prefix="files-read-at-load-test-") as temporary:
    root = Path(temporary).resolve()
    (root / "lib").mkdir()
    (root / "lib" / "beside-common.py").write_text("VALUE = 5\n")
    (root / "program.py").write_text(
        "import os\n"
        "try:\n    open('not-present-optional-plugin.py').close()\n"
        "except FileNotFoundError:\n    pass\n"
        "os.chdir('lib')\n"
        "open('beside-common.py').close()\n")
    listed = lister.list_python_program_repository_files_loaded_at_import(root, "program.py")
    check("a file opened by a relative path after the program changed directory is listed by "
          "where it is, and a missing file it probed for is left out",
          listed == ["program.py", "lib/beside-common.py"], listed)

    (root / "program.py").write_text("VALUE = 6\n")
    saved_encoding = os.environ.get("PYTHONIOENCODING")
    os.environ["PYTHONIOENCODING"] = "utf-16"
    try:
        listed = lister.list_python_program_repository_files_loaded_at_import(root, "program.py")
        check("an output encoding set in the environment does not hide the list",
              listed == ["program.py"], listed)
    except RuntimeError as error:
        check("an output encoding set in the environment does not hide the list", False, str(error))
    finally:
        if saved_encoding is None:
            os.environ.pop("PYTHONIOENCODING", None)
        else:
            os.environ["PYTHONIOENCODING"] = saved_encoding

listed = lister.list_python_program_repository_files_loaded_at_import(REPO_ROOT, "scripts/run-all-test-suites.py")
check("the test runner loads and is listed first, with the modules it loads",
      listed[0] == "scripts/run-all-test-suites.py" and len(listed) > 1
      and all((REPO_ROOT / relative).is_file() for relative in listed), listed)

verdict.nn_test_suite_verdict_line_print_and_exit(len(passed), len(failed))
