#!/usr/bin/env python3
"""Tests for timeshift-newest-snapshot-file-name-list-write.py.

Run: python3 scripts/timeshift-newest-snapshot-file-name-list-write-test.py
Prints one line per case and exits non-zero if any case fails.

Every case runs the program for real against a fake snapshot tree in a
temporary directory; a failing `find` is injected by a fake `find` first on
PATH, since a real one cannot be made to fail reliably for every user, and a
failing write by a file-size limit on the run.
"""

import contextlib
import gzip
import importlib.util
import io
import os
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

PROGRAM = Path(__file__).resolve().with_name("timeshift-newest-snapshot-file-name-list-write.py")
failures = []


def check(name, condition, detail=""):
    print("%s  %s%s" % ("PASS" if condition else "FAIL", name, "" if condition else " — " + detail))
    if not condition:
        failures.append(name)


def run(snapshot_root, list_directory, path_prefix=None):
    environment = dict(os.environ)
    if path_prefix:
        environment["PATH"] = path_prefix + os.pathsep + environment["PATH"]
    return subprocess.run([sys.executable, str(PROGRAM), "--snapshot-root", str(snapshot_root),
                           "--list-directory", str(list_directory)],
                          capture_output=True, text=True, env=environment)


def snapshot(root, name, files, complete=True):
    for relative in files:
        path = Path(root, name, "localhost", "home", "nedlern", relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n")
    if complete:
        Path(root, name, "info.json").write_text("{}\n")


def listed(path):
    with gzip.open(path, "rt") as stream:
        return stream.read().split("\0")[:-1]


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp, "snapshots")
    lists = Path(tmp, "lists")
    snapshot(root, "2026-08-13_10-00-00", ["agents/seat-a/old.md"])
    snapshot(root, "2026-08-14_11-35-50", ["agents/seat-a/new.md", "Projects/nedsnodes/docs/x.md", "elsewhere/y.md"])

    result = run(root, lists)
    newest_list = Path(lists, "2026-08-14_11-35-50.nul-terminated-paths.gz")
    check("a first run exits 0 and prints nothing", result.returncode == 0 and not result.stdout and not result.stderr,
          "%s %r %r" % (result.returncode, result.stdout, result.stderr))
    check("it writes the newest snapshot's list, named after that snapshot", newest_list.is_file(),
          str(sorted(os.listdir(lists))))
    paths = listed(newest_list)
    check("the list holds the snapshot paths under the search roots, the seat-glob root included",
          str(Path(root, "2026-08-14_11-35-50", "localhost", "home/nedlern/agents/seat-a/new.md")) in paths
          and str(Path(root, "2026-08-14_11-35-50", "localhost", "home/nedlern/Projects/nedsnodes/docs/x.md")) in paths,
          str(paths))
    check("the list leaves out folders outside the search roots, and the older snapshot",
          not any("elsewhere" in p or "2026-08-13" in p for p in paths), str(paths))
    check("no temporary file is left in the list directory", sorted(os.listdir(lists)) == [newest_list.name],
          str(sorted(os.listdir(lists))))

    before = newest_list.stat().st_mtime_ns
    result = run(root, lists)
    check("a run when the newest snapshot is already listed does nothing",
          result.returncode == 0 and newest_list.stat().st_mtime_ns == before, "%s %r" % (result.returncode, result.stderr))

    snapshot(root, "2026-08-15_09-00-00", ["agents/seat-a/newer.md"])
    result = run(root, lists)
    check("a new snapshot gets its list and the older list is deleted",
          result.returncode == 0 and sorted(os.listdir(lists)) == ["2026-08-15_09-00-00.nul-terminated-paths.gz"],
          "%s %r %s" % (result.returncode, result.stderr, sorted(os.listdir(lists))))

    snapshot(root, "2026-08-15_10-00-00", ["agents/seat-a/still-being-written.md"], complete=False)
    result = run(root, lists)
    check("a newest snapshot Timeshift is still writing, with no info.json, is passed over for the newest complete one",
          result.returncode == 0 and sorted(os.listdir(lists)) == ["2026-08-15_09-00-00.nul-terminated-paths.gz"],
          "%s %r %s" % (result.returncode, result.stderr, sorted(os.listdir(lists))))

    fake_bin = Path(tmp, "fake-bin")
    fake_bin.mkdir()
    fake_find = Path(fake_bin, "find")
    fake_find.write_text("#!/bin/sh\necho 'find: injected failure' >&2\nexit 1\n")
    fake_find.chmod(0o755)
    snapshot(root, "2026-08-16_09-00-00", ["agents/seat-a/newest.md"])
    result = run(root, lists, path_prefix=str(fake_bin))
    check("a find that fails exits 1, names the snapshot and find's error, and says what to do",
          result.returncode == 1 and "find over snapshot 2026-08-16_09-00-00 failed (exit 1) — find: injected failure"
          in result.stderr and "Send the FAILED line above to the agent-seat pr-review-maintenance-findings-batch-fix-agent" in result.stderr, "%s %r" % (result.returncode, result.stderr))
    check("a failed find keeps the previous list and leaves no partial file",
          sorted(os.listdir(lists)) == ["2026-08-15_09-00-00.nul-terminated-paths.gz"], str(sorted(os.listdir(lists))))

    def no_file_may_grow():
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))

    result = subprocess.run([sys.executable, str(PROGRAM), "--snapshot-root", str(root), "--list-directory",
                             str(lists)], capture_output=True, text=True, preexec_fn=no_file_may_grow,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    check("a list that cannot be written exits 1 with the error, keeps the previous list and leaves no partial file",
          result.returncode == 1 and "FAILED: [Errno" in result.stderr and "File too large" in result.stderr
          and sorted(os.listdir(lists)) == ["2026-08-15_09-00-00.nul-terminated-paths.gz"],
          "%s %r %s" % (result.returncode, result.stderr, sorted(os.listdir(lists))))
    check("... and does not say no list is there, since the previous one is and is searched",
          "Until this program succeeds" not in result.stderr, result.stderr)
    result = run(root, Path(tmp, "no-lists"), path_prefix=str(fake_bin))
    check("a failure that leaves no list says a bare-name search reports Timeshift as not searched",
          result.returncode == 1 and "Until this program succeeds, a bare-name search of Timeshift" in result.stderr,
          "%s %r" % (result.returncode, result.stderr))

    flooding_bin = Path(tmp, "flooding-bin")
    flooding_bin.mkdir()
    Path(flooding_bin, "find").write_text("#!/bin/sh\ni=0\nwhile [ $i -lt 20000 ]; do "
                                          "echo \"find: '/x/$i': Permission denied\" >&2; i=$((i+1)); done\n"
                                          "echo /listed/path\nexit 1\n")
    Path(flooding_bin, "find").chmod(0o755)
    try:
        result = subprocess.run([sys.executable, str(PROGRAM), "--snapshot-root", str(root), "--list-directory",
                                 str(lists)], capture_output=True, text=True, timeout=60,
                                env=dict(os.environ, PATH=str(flooding_bin) + os.pathsep + os.environ["PATH"]))
        flooded = result.returncode == 1 and "find: '/x/0': Permission denied" in result.stderr
        detail = "%s %r" % (result.returncode, result.stderr[-300:])
    except subprocess.TimeoutExpired:
        flooded, detail = False, "the run hung for 60 s"
    check("a find whose errors overflow a pipe buffer still finishes and reports its first error", flooded, detail)

    Path(lists, "2026-08-15_09-00-00.nul-terminated-paths.gz").unlink()
    Path(lists, "2026-08-15_09-00-00.nul-terminated-paths.gz").mkdir()
    result = run(root, lists)
    check("an older list that cannot be deleted makes the run exit 1, with the new list in place",
          result.returncode == 1 and "FAILED" in result.stderr and "Until this program succeeds" not in result.stderr
          and Path(lists, "2026-08-16_09-00-00.nul-terminated-paths.gz").is_file(), "%s %r" % (result.returncode, result.stderr))

    result = run(Path(tmp, "no-such-root"), lists)
    check("a missing snapshot root exits 1 and asks whether the backup drive is mounted",
          result.returncode == 1 and "is the backup drive mounted?" in result.stderr
          and "Tell the user the backup drive is not mounted on ned-box" in result.stderr,
          "%s %r" % (result.returncode, result.stderr))

    Path(tmp, "empty", "2026-08-17_09-00-00").mkdir(parents=True)
    result = run(Path(tmp, "empty"), lists)
    check("a snapshot root with no complete snapshot exits 1",
          result.returncode == 1 and "holds no complete snapshot, one with info.json" in result.stderr,
          "%s %r" % (result.returncode, result.stderr))

    spec = importlib.util.spec_from_file_location("timeshift_list_writer", PROGRAM)
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)

    linked_root = Path(tmp, "linked-root")
    snapshot(linked_root, "2026-08-13_10-00-00", ["agents/seat-a/held.md"])
    snapshot(Path(tmp, "live"), "elsewhere", ["agents/seat-a/live.md"])
    os.symlink(Path(tmp, "live", "elsewhere"), Path(linked_root, "2099-01-01_00-00-00"))
    Path(linked_root, "2099-01-02_00-00-00").mkdir()
    Path(linked_root, "2099-01-02_00-00-00", "info.json").write_text("{}\n")
    os.symlink(Path(tmp, "live", "elsewhere", "localhost"), Path(linked_root, "2099-01-02_00-00-00", "localhost"))
    check("a snapshot entry, or a snapshot's localhost, that is a symlink is passed over for the newest real snapshot",
          writer.newest_snapshot(str(linked_root)) == "2026-08-13_10-00-00", writer.newest_snapshot(str(linked_root)))

    concurrent = Path(tmp, "concurrent")
    concurrent.mkdir()
    for name in ("2026-08-13_10-00-00", "2026-08-14_11-35-50", "2026-08-15_09-00-00"):
        Path(concurrent, name + writer.finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX).write_bytes(b"")
    writer.delete_older_lists(str(concurrent), str(Path(concurrent, "2026-08-14_11-35-50"
                                                        + writer.finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX)))
    check("a run that indexed an older snapshot keeps the newer list another run published meanwhile",
          sorted(os.listdir(concurrent)) == ["2026-08-14_11-35-50.nul-terminated-paths.gz",
                                             "2026-08-15_09-00-00.nul-terminated-paths.gz"],
          str(sorted(os.listdir(concurrent))))

    linked_roots = Path(tmp, "linked-roots")
    live_tree = Path(tmp, "live-tree")
    for name in ("agents/live-only", "elsewhere"):
        Path(live_tree, name).mkdir(parents=True)
        Path(live_tree, name, "live.md").write_text("x\n")
    inside = Path(linked_roots, "2026-08-14_11-35-50", "localhost")
    held_tree = Path(str(inside) + str(live_tree))
    for name in ("agents/seat-a", "target"):
        Path(held_tree, name).mkdir(parents=True)
        Path(held_tree, name, "held.md").write_text("x\n")
    os.symlink(Path(live_tree, "target"), Path(held_tree, "agents", "linked-seat"))
    os.symlink(Path(live_tree, "elsewhere"), Path(held_tree, "agents", "seat-linked-out"))
    os.symlink(live_tree, Path(inside, "projects"))
    os.symlink("n" * 300, Path(held_tree, "agents", "seat-linked-to-too-long-a-name"))
    os.symlink("..", Path(held_tree, "agents", "seat-linked-above"))
    roots = ("/projects/agents/*", "/projects/target", "/projects/elsewhere", "/missing/*")
    printed = io.StringIO()
    Path(tmp, "linked-lists").mkdir()
    with contextlib.redirect_stdout(printed):
        linked_list = writer.write_list(str(linked_roots), "2026-08-14_11-35-50", str(Path(tmp, "linked-lists")), roots)
    agents = Path(held_tree, "agents")
    expected = [Path(agents, name) for name in (
        "linked-seat", "seat-a", "seat-a/held.md", "seat-linked-above", "seat-linked-out",
        "seat-linked-to-too-long-a-name")] + [Path(held_tree, "target"), Path(held_tree, "target", "held.md")]
    check("a search root reached through a symlink is walked where that leads inside the snapshot, one that is a "
          "symlink is listed as the link and not walked, and live directories are never listed",
          sorted(listed(linked_list)) == sorted(str(path) for path in expected), str(listed(linked_list)))
    check("each root that is a symlink to something not listed is named on a line of its own, and one whose target is "
          "listed is not", [line.split("'")[1] for line in printed.getvalue().splitlines()] == [
              str(Path(agents, name)) for name in (
                  "seat-linked-above", "seat-linked-out", "seat-linked-to-too-long-a-name")], printed.getvalue())
    if os.geteuid():
        locked = Path(held_tree, "locked")
        Path(locked, "seat").mkdir(parents=True)
        os.symlink(Path(live_tree, "locked", "seat"), Path(agents, "seat-linked-to-unreadable"))
        locked.chmod(0)
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed):
                linked_list = writer.write_list(str(linked_roots), "2026-08-14_11-35-50",
                                                str(Path(tmp, "linked-lists")), roots)
            detail = str(listed(linked_list))
        except OSError as error:
            detail = str(error)
        locked.chmod(0o755)
        check("a search root that is a symlink to a directory that cannot be read is listed as the link, and named",
              str(Path(agents, "seat-linked-to-unreadable")) in detail
              and "seat-linked-to-unreadable" in printed.getvalue(), detail + printed.getvalue())

    writer.SCHEDULED_JOBS_TABLE = Path(tmp, "no-such-table.json")
    check("an unreadable scheduled-jobs table makes the failure message name the job and the table instead of an owner",
          writer.job_owner() == "the owner of job %s in %s" % (writer.JOB_NAME, writer.SCHEDULED_JOBS_TABLE),
          writer.job_owner())

if failures:
    print("\n%d case(s) failed: %s" % (len(failures), "; ".join(failures)))
    sys.exit(1)
print("\nall cases passed")
