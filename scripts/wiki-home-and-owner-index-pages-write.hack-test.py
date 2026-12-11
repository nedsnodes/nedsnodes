#!/usr/bin/env python3
"""Tests for scripts/wiki-home-and-owner-index-pages-write.hack.py, each on a scratch git repository.

Run: python3 scripts/wiki-home-and-owner-index-pages-write.hack-test.py
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

PROGRAM = Path(__file__).resolve().with_name("wiki-home-and-owner-index-pages-write.hack.py")
FAILURES = []


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + ("" if condition else f"  -- {detail}"))
    if not condition:
        FAILURES.append(name)


def repository(files, table):
    root = Path(tempfile.mkdtemp(prefix="wiki-index-test-"))
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    table_path = root / "docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json"
    table_path.parent.mkdir(parents=True, exist_ok=True)
    table_path.write_text(json.dumps(table))
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def run(root, *arguments):
    return subprocess.run([sys.executable, str(PROGRAM), "--repository", str(root), *arguments],
                          capture_output=True, text=True)


FILES = {
    "docs/issues/12-fix-the-walk.md": "---\nissue: x\n---\n\n# Fix the walk\n",
    "docs/issues/3-first.md": "# First issue\n",
    "docs/nedsnodes-wiki/nedsnodes-glossary.md": "# nedsnodes glossary\n",
    ".claude/skills/walk-me-through/SKILL.md": "no heading here\n",
    "docs/drafts/new-draft.md": "# A new draft\n",
}
TABLE = {"owners": {"walk-master": "Approval-walks.", "project": "The project as a whole."},
         "files": {"docs/issues/12-fix-the-walk.md": "walk-master", "docs/issues/3-first.md": "walk-master",
                   ".claude/skills/walk-me-through/SKILL.md": "walk-master",
                   "docs/nedsnodes-wiki/nedsnodes-glossary.md": "project", "docs/issues/99-gone.md": "project"}}


def test_pages_are_written():
    root = repository(FILES, TABLE)
    result = run(root)
    check("a run exits 0", result.returncode == 0, result.stderr)
    walk = (root / "docs/nedsnodes-wiki/index/walk-master.md").read_text()
    check("an owner page lists its GHI-MDs by number with their titles",
          walk.index("GHI 3: [First issue]") < walk.index("GHI 12: [Fix the walk](../../issues/12-fix-the-walk.md)"),
          walk)
    check("a file with no heading is listed by its file name", "[SKILL.md](../../../.claude/skills/walk-me-through/SKILL.md)" in walk, walk)
    home = (root / "docs/nedsnodes-wiki/nedsnodes-home.md").read_text()
    check("the home page links each owner page with its count", "[walk-master](index/walk-master.md) (3 files)" in home, home)
    check("the home page lists a tracked file the table lacks", "docs/drafts/new-draft.md" in home, home)
    table = json.loads((root / "docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json").read_text())
    check("a listed file git no longer tracks is dropped from the table", "docs/issues/99-gone.md" not in table["files"]
          and "docs/issues/3-first.md" in table["files"], table)
    check("--check passes right after a run", run(root, "--check").returncode == 0)


def test_check_finds_stale_pages():
    root = repository(FILES, TABLE)
    run(root)
    (root / "docs/issues/3-first.md").write_text("# First issue, renamed\n")
    result = run(root, "--check")
    check("--check exits 1 when a title changed", result.returncode == 1, result.stdout)
    check("--check names the stale page", "index/walk-master.md" in result.stdout, result.stdout)


def test_unknown_owner_fails_and_writes_nothing():
    bad = {"owners": {"project": "x"}, "files": {"docs/issues/3-first.md": "nobody"}}
    root = repository(FILES, bad)
    result = run(root)
    check("an owner the table does not describe exits 1 and names it",
          result.returncode == 1 and "nobody" in result.stderr, result.stderr)
    check("nothing is written after a failure", not (root / "docs/nedsnodes-wiki/nedsnodes-home.md").exists())


def test_owner_name_that_is_not_a_plain_name_fails():
    bad = {"owners": {"../x": "y"}, "files": {}}
    root = repository(FILES, bad)
    result = run(root)
    check("an owner name with a slash exits 1 and names it", result.returncode == 1 and "../x" in result.stderr,
          result.stderr)


def test_tracked_file_missing_from_disk_fails_plainly():
    root = repository(FILES, TABLE)
    (root / "docs/issues/3-first.md").unlink()
    result = run(root)
    check("a tracked file missing from the working tree exits 1 with its path, not a traceback",
          result.returncode == 1 and "docs/issues/3-first.md" in result.stderr and "Traceback" not in result.stderr,
          result.stderr)


def test_invalid_table_fails():
    root = repository(FILES, TABLE)
    (root / "docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json").write_text("{not json")
    result = run(root)
    check("a table that is not JSON exits 1", result.returncode == 1 and "cannot read" in result.stderr,
          result.stderr)


def main():
    for name, function in list(globals().items()):
        if name.startswith("test_"):
            function()
    if FAILURES:
        print(f"\n{len(FAILURES)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
