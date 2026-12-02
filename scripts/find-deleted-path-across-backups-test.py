#!/usr/bin/env python3
"""Tests for find-deleted-path-across-backups.py.

Run: python3 scripts/find-deleted-path-across-backups-test.py
Prints one line per case and exits non-zero if any case fails.

Nothing here touches a real backup. Every case replaces the module's single
`run_command` seam with a fake that answers from a table, so the four surfaces
are exercised without ssh, without the backup drive, and without sudo.

The cases that matter most are the UNAVAILABLE ones. A surface that cannot be
read must never render as "not found", because an agent told "not found" stops
looking. Each blocked surface therefore has a case asserting both the status
AND that the output says what to do about it.
"""

import atexit
import contextlib
import errno
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# A variable that redirects git, left in this process, would send the scratch
# repositories' git writes into the repository it names. Removed before any
# git runs, so the programs this suite starts inherit the removal too.
_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

# Every copy this suite makes lands in a scratch folder, never in the user's Downloads.
FOUND_COPIES_SCRATCH = tempfile.mkdtemp(prefix="find-deleted-path-found-copies-test-")
os.environ["FIND_DELETED_PATH_FOUND_COPIES_ROOT"] = FOUND_COPIES_SCRATCH


def remove_found_copies_scratch_left_by_a_run_that_raised():
    # A run that reaches the end removes the folder there, where a failure can still fail the suite; this
    # covers a run that raised or got Ctrl-C, whose exit status is already nonzero.
    if os.path.isdir(FOUND_COPIES_SCRATCH):
        try:
            shutil.rmtree(FOUND_COPIES_SCRATCH)
        except OSError as error:
            print("the found-copies scratch folder %s could not be removed: %s: %s"
                  % (FOUND_COPIES_SCRATCH, type(error).__name__, error), file=sys.stderr)


atexit.register(remove_found_copies_scratch_left_by_a_run_that_raised)

MODULE_PATH = Path(__file__).with_name("find-deleted-path-across-backups.py")
spec = importlib.util.spec_from_file_location("find_deleted_path_across_backups", MODULE_PATH)
finder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finder)

FOUND = finder.FOUND
NOT_FOUND = finder.NOT_FOUND
UNAVAILABLE = finder.UNAVAILABLE

failures = []


def git_sources(report):
    """The "<commit>:<path>" of each git version the report will copy."""
    return [version.source for version in report.versions if version.kind == "git"]


def version_sources(report):
    """(kind, source) of each version the report will copy."""
    return [(version.kind, version.source) for version in report.versions]


def check(name, condition, detail=""):
    if condition:
        print("PASS  %s" % name)
    else:
        print("FAIL  %s%s" % (name, (" — " + str(detail)) if detail else ""))
        failures.append(name)


def git_redirecting_variables_reaching_git():
    """Each variable the test runner strips that this process still holds, and
    each place git resolves, in a scratch repository, outside that repository."""
    leaked = [name for name in _git_environment_fixture.GIT_REDIRECTING_ENVIRONMENT_VARIABLES
              if name in os.environ]
    with tempfile.TemporaryDirectory() as scratch:
        repository = Path(scratch).resolve()
        subprocess.run(["git", "-C", str(repository), "init", "-q"], env=dict(os.environ),
                       capture_output=True, check=False)
        resolved = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "--path-format=absolute",
             "--show-toplevel", "--git-dir", "--git-common-dir",
             "--git-path", "index", "--git-path", "objects"],
            env=dict(os.environ), capture_output=True, text=True, check=False)
        outside = [line for line in resolved.stdout.splitlines()
                   if not Path(line).resolve().is_relative_to(repository)]
        if resolved.returncode != 0:
            outside.append("git rev-parse exit %d: %s" % (resolved.returncode, resolved.stderr.strip()))
    return leaked, outside


_leaked, _outside = git_redirecting_variables_reaching_git()
check("no variable that redirects git reaches this suite's git: a scratch repository's "
      "work tree, git directory, index and objects all resolve inside it",
      not _leaked and not _outside, "still set: %s; resolved outside: %s" % (_leaked, _outside))


class FakeRunner:
    """Answers commands from a table of (match-substring -> (code, out, err))."""

    def __init__(self, table, default=(1, "", "")):
        self.table = table
        self.default = default
        self.calls = []

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        self.calls.append(joined)
        for needle, answer in self.table:
            if needle in joined:
                return answer(argv) if callable(answer) else answer
        return self.default


def top_level_is_the_directory_given(argv):
    """Answer git -C <directory> rev-parse --show-toplevel as a repository's top level would."""
    return 0, argv[2] + "\n", ""


def tree_holds_the_path(argv):
    """Answer git ls-tree -z <commit> -- <path> as a tree that holds <path> would."""
    return 0, "100644 blob %s\t%s\0" % ("0" * 40, argv[-1]), ""


class LocalShellRunner(FakeRunner):
    """Answers `ssh <host> <script>` by running <script> through a local bash.

    The two box surfaces are shell scripts this tool generates and ships over
    ssh; a table can only check their text. Running them for real against a
    fake tree under `home` is what catches a script that reports "searched"
    while it looked nowhere. HOME is pointed at the fake tree so `~` and
    `$HOME` land there; cwd is the tree too, so a stray unquoted glob cannot
    match files in this repository and hide a quoting bug. Every other command
    still answers from the table.
    """

    def __init__(self, table, home):
        FakeRunner.__init__(self, table)
        self.home = str(home)

    def __call__(self, argv, timeout=None, cwd=None):
        if argv[0] != "ssh":
            return FakeRunner.__call__(self, argv, timeout, cwd)
        self.calls.append(" ".join(argv))
        completed = subprocess.run(
            ["bash", "-c", argv[-1]],
            cwd=self.home,
            env=dict(os.environ, HOME=self.home),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        return completed.returncode, completed.stdout.decode(errors="replace"), completed.stderr.decode(errors="replace")


# --------------------------------------------------------------------------
# path matching
# --------------------------------------------------------------------------

check("suffix match on a full path", finder.path_matches("a/b/c.md", "a/b/c.md"))
check("suffix match on a trailing fragment", finder.path_matches("docs/a/b/c.md", "b/c.md"))
check("suffix match on a bare basename", finder.path_matches("docs/a/b/c.md", "c.md"))
check("no match on a partial component",
      not finder.path_matches("docs/notes.md", "otes.md"),
      "matching mid-component would make 'notes.md' find 'my-notes.md'")
check("a leading './' is ignored on either side",
      finder.path_matches("./a/b.md", "a/b.md") and finder.path_matches("a/b.md", "./a/b.md"))
check("a dotfile keeps its dot: '.env' does not match 'scripts/env'",
      not finder.path_matches("scripts/env", ".env"),
      "lstrip('./') strips every leading dot, so '.env' became 'env' and matched the wrong file")
check("a dotfile still matches itself by suffix",
      finder.path_matches("config/.env", ".env"))

# The narrow trigger for the dotfile defect: no exact pathspec match (so the
# suffix scan runs) and some non-dot path ends with the same remainder.
git_dotfile = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "\n", "")),
    ("--name-only", (0, "scripts/env\0README.md\0", "")),
    # scripts/env is alive and well in history; the fixture must let the
    # wrong match go all the way to a FOUND, or the case proves nothing.
    ("log --all --full-history --format=%H|%ad|%s", (0, "ba432e8e5|2026-08-20|add env\n", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s", (0, "ba432e8e5|0a0a0a0a0|1787000000|2026-08-20|add env\n", "")),
    ("ls-tree -z", tree_holds_the_path),
])
report = finder.search_git(".env", "/repo", git_dotfile)
check("a request for '.env' is NOT FOUND when history only has 'scripts/env'",
      report.status == NOT_FOUND,
      "was FOUND with a version to copy from scripts/env: %s" % git_sources(report))

# --------------------------------------------------------------------------
# local snapshots — the surface that needs no password
# --------------------------------------------------------------------------

# `tmutil listlocalsnapshots /System/Volumes/Data` as this Mac printed it on
# 2026-08-31: a header line, the .local snapshots, and com.apple.os.update-*
# entries that belong to the System volume and could never hold a working file.
LOCAL_SNAPSHOT_LIST = (0,
                       "Snapshots for volume group containing disk /System/Volumes/Data:\n"
                       "com.apple.TimeMachine.2026-08-30-124711.local\n"
                       "com.apple.TimeMachine.2026-08-31-105031.local\n"
                       "com.apple.TimeMachine.2026-08-31-115113.local\n"
                       "com.apple.os.update-MSUPrepareUpdate\n", "")
MOUNTS_FINE = ("mount_apfs", (0, "", ""))
RELEASES_FINE = ("diskutil unmount", (0, "", ""))
LISTS_SNAPSHOTS = ("tmutil listlocalsnapshots", LOCAL_SNAPSHOT_LIST)

# The case that proves this surface earns its place: /private/tmp/claude-501 is
# [Excluded] from Time Machine, so the external disk holds nothing under the
# scratchpad every agent is told to write intermediate work to, but it IS in the
# whole-volume local snapshots. Ten files were recovered out of the 11:51
# snapshot on 2026-08-31 with no password typed.
REAPED = "/private/tmp/claude-501/w/scratchpad/reaped.md"
# /private/tmp, not /tmp: `mount` reports the resolved spelling, and the script
# compares its own mount point against that table. See the constant's own
# comment for what the /tmp spelling cost.
MOUNT_POINT = "/private/tmp/find-deleted-path-across-backups-local-snapshot-ro-%d" % os.getpid()
MOUNT_POINT_TMP_SPELLING = "/tmp/find-deleted-path-across-backups-local-snapshot-ro-%d" % os.getpid()
check("the local-snapshot mount point is this run's own, named by its process ID",
      finder.LOCAL_SNAPSHOT_MOUNT_POINT == MOUNT_POINT, finder.LOCAL_SNAPSHOT_MOUNT_POINT)

local_hit = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (0, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", local_hit)
check("a path in every local snapshot is FOUND, newest first",
      report.status == FOUND and any(l.strip() == "com.apple.TimeMachine.2026-08-31-115113.local"
                                     for l in report.lines),
      "%s %s" % (report.status, report.lines))
FOUND_COPIES_FOLDER = finder.found_copies_folder().path
check("the recovery command mounts the newest snapshot holding it and copies the file into the found-copies "
      "folder, never over the original",
      report.recovery == [
          "mkdir -p %s && mount_apfs -o ro -s com.apple.TimeMachine.2026-08-31-115113.local "
          "/System/Volumes/Data %s" % (MOUNT_POINT, MOUNT_POINT),
          "mkdir -p %s && cp -n %s%s %s/localsnapshot-2026-08-31T1151-reaped.md && diskutil unmount %s"
          % (FOUND_COPIES_FOLDER, MOUNT_POINT, REAPED, FOUND_COPIES_FOLDER, MOUNT_POINT),
      ],
      str(report.recovery))
check("the found-copies folder is the scratch root the environment names, under the time of the search",
      FOUND_COPIES_FOLDER.startswith(FOUND_COPIES_SCRATCH + os.sep)
      and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{6}Z", os.path.basename(FOUND_COPIES_FOLDER)) is not None,
      FOUND_COPIES_FOLDER)
check("... and that printed mount-and-copy counts as a copy command, so the run exits 5 until it is run",
      report.prints_copy_command and finder.exit_status([report]) == finder.EXIT_FOUND_COPY_COMMAND_PRINTED,
      "%s %s" % (report.prints_copy_command, finder.exit_status([report])))
check("... and the agent runs that command itself, since it asks for no password",
      not report.copy_command_may_ask_password
      and "Nothing was copied yet: run the commands printed under local snapshots yourself, in order, since they "
          "ask for no password. Each surface's commands copy a version into" in finder.render_summary([report]),
      finder.render_summary([report]))
check("no sudo is asked for anywhere on this surface — that is its entire point",
      not any("sudo" in c for c in local_hit.calls) and not any("sudo" in c for c in report.recovery),
      "%s %s" % (local_hit.calls, report.recovery))
check("the report says plainly that no password was needed",
      any("no password needed" in l for l in report.lines), str(report.lines))
check("a com.apple.os.update-* snapshot is never mounted: it is the System volume's, not the Data volume's",
      not any("os.update" in c for c in local_hit.calls), str(local_hit.calls))
check("every snapshot that was mounted is released again",
      sum(1 for c in local_hit.calls if c.startswith("mount_apfs")) == 3
      and sum(1 for c in local_hit.calls if c.startswith("diskutil unmount")) == 3,
      str(local_hit.calls))
check("mount_apfs is given the Data volume's mount point, so there is no device node to go stale",
      all("/System/Volumes/Data" in c for c in local_hit.calls if c.startswith("mount_apfs")),
      str(local_hit.calls))

local_miss = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", local_miss)
check("a path in none of the snapshots is NOT FOUND, naming the range actually searched",
      report.status == NOT_FOUND
      and any(l == "searched com.apple.TimeMachine.2026-08-30-124711.local .. "
                   "com.apple.TimeMachine.2026-08-31-115113.local and none of them has it"
              for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("an absolute path carries no repo-relative caveat, because nothing was guessed at",
      not any("read as a path relative" in l for l in report.lines), str(report.lines))

local_test_times_out = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE,
                                   ("test -e", (124, "", "timed out after 30s: test -e"))])
report = finder.search_local_snapshots(REAPED, "/repo", FakeRunner(
    [LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (-15, "", ""))]))
check("a local snapshot whose test -e is killed by a signal, a negative exit, is UNAVAILABLE, neither hit nor miss",
      report.status == UNAVAILABLE and any("exited -15 — no error text" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

report = finder.search_local_snapshots(REAPED, "/repo", local_test_times_out)
check("a local snapshot whose test -e fails with an exit other than 1 is UNAVAILABLE with test's words, not NOT FOUND",
      report.status == UNAVAILABLE
      and any(l.startswith("could not search com.apple.TimeMachine.2026-08-31-115113.local") and "exited 124 — timed out"
              in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# Every failure of mount_apfs is reported verbatim and never classified: a
# snapshot that would not open was NOT searched, and calling that "not there" is
# the conflation this file exists to refuse. Exit 77 "Operation not permitted"
# is what an already-occupied mount point gave on 2026-08-31.
local_wont_mount = FakeRunner([
    LISTS_SNAPSHOTS, RELEASES_FINE,
    ("mount_apfs", (77, "", "mount_apfs: volume could not be mounted: Operation not permitted\n")),
])
report = finder.search_local_snapshots(REAPED, "/repo", local_wont_mount)
check("a local snapshot that will not mount is UNAVAILABLE, never 'none of them has it'",
      report.status == UNAVAILABLE and not any("none of them has it" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... quoting mount_apfs verbatim and naming the snapshot",
      any(l.startswith("could not search com.apple.TimeMachine.2026-08-31-115113.local")
          and "Operation not permitted" in l for l in report.lines),
      str(report.lines))
check("... collapsing the identical message from the other snapshots instead of repeating it",
      sum(1 for l in report.lines if l.startswith("could not search")) == 1
      and any(l.strip() == "... and 2 more snapshot(s) with the same message" for l in report.lines),
      str(report.lines))
check("a refused mount is not followed by a release of it",
      not any(c.startswith("diskutil unmount") for c in local_wont_mount.calls),
      str(local_wont_mount.calls))
check("... and the mount command handed back for it still asks for no sudo",
      report.recovery and "mount_apfs -o ro -s" in report.recovery[0]
      and not any("sudo" in c for c in report.recovery),
      str(report.recovery))


class OneSnapshotRefusesRunner(FakeRunner):
    """Every snapshot mounts except the newest, which refuses."""

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if joined.startswith("mount_apfs") and "2026-08-31-115113" in joined:
            self.calls.append(joined)
            return (66, "", "mount_apfs: volume could not be mounted: No such file or directory\n")
        return FakeRunner.__call__(self, argv, timeout, cwd)


local_mixed = OneSnapshotRefusesRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", local_mixed)
check("one refused snapshot among searched-and-empty ones is UNAVAILABLE, listing both",
      report.status == UNAVAILABLE
      and any(l.startswith("could not search com.apple.TimeMachine.2026-08-31-115113.local") for l in report.lines)
      and any("2026-08-31-105031.local and none of them has it" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))


# A mount point left occupied poisons the whole rest of the walk: every later
# mount_apfs fails with exit 77 on the MOUNT POINT, not on the snapshot. Seen
# twice on 2026-08-31 running this surface against this Mac's real snapshots —
# plain `umount` returned "Resource busy -- try 'diskutil unmount'", the first
# version ignored that exit code, and a run that had searched six snapshots
# reported the other twelve as though each had refused on its own account.
class ReleaseFailsRunner(FakeRunner):
    """Every snapshot mounts and tests fine; the first one will not release."""

    def __init__(self, table):
        FakeRunner.__init__(self, table)
        self.releases = 0

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if joined.startswith("diskutil unmount"):
            self.calls.append(joined)
            self.releases += 1
            return (1, "", "umount(%s): Resource busy -- try 'diskutil unmount'\n" % MOUNT_POINT)
        return FakeRunner.__call__(self, argv, timeout, cwd)


stuck_miss = ReleaseFailsRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, ("test -e", (1, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", stuck_miss)
check("a snapshot that will not release stops the walk instead of poisoning it",
      sum(1 for c in stuck_miss.calls if c.startswith("mount_apfs")) == 1,
      str(stuck_miss.calls))
check("the snapshots the walk never reached say so, naming the one still mounted",
      report.status == UNAVAILABLE
      and any(l.startswith("could not search com.apple.TimeMachine.2026-08-31-105031.local — not reached: "
                           "com.apple.TimeMachine.2026-08-31-115113.local stayed mounted on")
              and "Resource busy" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and the first command handed back clears the mount point, before anything that needs it",
      report.recovery[0] == "diskutil unmount " + MOUNT_POINT, str(report.recovery))

stuck_hit = ReleaseFailsRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, ("test -e", (0, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", stuck_hit)
check("a hit in a snapshot that then will not release is still FOUND",
      report.status == FOUND and any(l.startswith("1 snapshot(s) still have it") for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and its recovery clears the mount point first, or every command below would fail on it",
      report.recovery[0] == "diskutil unmount " + MOUNT_POINT
      and "mount_apfs -o ro -s" in report.recovery[1],
      str(report.recovery))

# The LAST snapshot in the walk is the one that reaches no `unsearched` entry to
# carry its failed release: the loop ends, the skip guard never runs again, and
# the run fell through to a bare NOT FOUND — exit 1, the docstring's only status
# meaning "stop looking" — from a run that had just wedged its own mount point,
# naming neither the snapshot nor the mount point (PR #222 review, finding 2).
# One snapshot in the list makes the first snapshot the last one.
LISTS_ONE_SNAPSHOT = ("tmutil listlocalsnapshots",
                      (0, "Snapshots for volume group containing disk /System/Volumes/Data:\n"
                          "com.apple.TimeMachine.2026-08-31-115113.local\n", ""))
stuck_last = ReleaseFailsRunner([LISTS_ONE_SNAPSHOT, MOUNTS_FINE, ("test -e", (1, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", stuck_last)
check("a failed release on the LAST snapshot is still reported, naming it and the mount point",
      any("com.apple.TimeMachine.2026-08-31-115113.local stayed mounted on " + MOUNT_POINT in l
          and "Resource busy" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and the mount point it left behind comes back as a command that clears it",
      report.recovery == ["diskutil unmount " + MOUNT_POINT], str(report.recovery))
# Every snapshot WAS opened and tested, and UNAVAILABLE means the surface could
# not be searched. The defect was the silence, not the status.
check("... and the status stays NOT FOUND, because the search itself was complete",
      report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))
check("... and it is not labelled 'not reached', which belongs to snapshots the walk stopped short of",
      not any("not reached" in l for l in report.lines), str(report.lines))


# macOS mounts local snapshots for its own use, and one that is already mounted
# cannot be mounted again — mount_apfs exits 75, "Resource busy". Measured
# 2026-08-31: the two NEWEST snapshots were both in that state within the hour,
# which is precisely the pair the "deleted it minutes ago" case needs, so
# reading them where they sit is what keeps the headline case working. A file
# copied out of one that day was 43391 bytes, byte-identical to the live one.
# The mount point below deliberately contains " (" so the parse is pinned.
LIVE_OS_MOUNT = ("/Volumes/com.apple.TimeMachine.localsnapshots/Backups.backupdb/"
                 "Ed (air)/2026-08-31-115113/Data")
STALE_OS_MOUNT = "/Volumes/stale/2026-08-30-124711/Data"
MOUNT_LISTING = (
    "/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)\n"
    "com.apple.TimeMachine.2026-08-31-115113.local@/dev/disk3s5 on %s "
    "(apfs, local, read-only, journaled, nobrowse, protect)\n"
    "com.apple.TimeMachine.2026-08-30-124711.local@/dev/disk3s5 on %s "
    "(apfs, local, read-only, journaled, nobrowse, protect)\n" % (LIVE_OS_MOUNT, STALE_OS_MOUNT))


class MountTableRunner(FakeRunner):
    """Answers the bare `mount` command from a listing; everything else from the table."""

    def __init__(self, table, mount_output):
        FakeRunner.__init__(self, table)
        self.mount_output = mount_output

    def __call__(self, argv, timeout=None, cwd=None):
        if argv == ["mount"]:
            self.calls.append("mount")
            return (0, self.mount_output, "")
        return FakeRunner.__call__(self, argv, timeout, cwd)


read_in_place = MountTableRunner([
    ("test -d " + LIVE_OS_MOUNT, (0, "", "")),
    ("test -d", (1, "", "")),          # the stale entry does not resolve
    ("test -e " + LIVE_OS_MOUNT, (0, "", "")),
    ("test -e", (1, "", "")),
    LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE,
], MOUNT_LISTING)
read_in_place_test_fails = MountTableRunner([
    ("test -d " + LIVE_OS_MOUNT, (0, "", "")),
    ("test -d", (1, "", "")),
    ("test -e " + LIVE_OS_MOUNT, (2, "", "test: injected failure")),
    ("test -e", (1, "", "")),
    LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE,
], MOUNT_LISTING)
report = finder.search_local_snapshots(REAPED, "/repo", read_in_place_test_fails)
check("a snapshot read where macOS has it mounted, whose test -e fails, is unsearched with test's words, not NOT FOUND",
      report.status == UNAVAILABLE
      and any(l.startswith("could not search com.apple.TimeMachine.2026-08-31-115113.local")
              and "exited 2 — test: injected failure" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

report = finder.search_local_snapshots(REAPED, "/repo", read_in_place)
check("a snapshot macOS already has mounted is read where it sits, not mounted again",
      report.status == FOUND
      and not any("mount_apfs" in c and "2026-08-31-115113" in c for c in read_in_place.calls),
      "%s %s" % (report.status, read_in_place.calls))
check("... and the report says so, since it is the difference between searched and not",
      any(l == "1 of them were read where macOS already had them mounted, mounting nothing: "
               "com.apple.TimeMachine.2026-08-31-115113.local" for l in report.lines),
      str(report.lines))
check("... and this run copies it straight out of that mount, with nothing to mount, release or run",
      version_sources(report) == [("file", LIVE_OS_MOUNT + REAPED)] and report.recovery == [],
      "%s %s" % (version_sources(report), report.recovery))
check("a mount point containing ' (' survives the parse, since the options paren is the last one",
      any(c == "test -d " + LIVE_OS_MOUNT for c in read_in_place.calls),
      str([c for c in read_in_place.calls if c.startswith("test -d")]))
check("a stale entry whose mount point does not resolve falls through to mounting it here",
      any("mount_apfs" in c and "2026-08-30-124711" in c for c in read_in_place.calls),
      str(read_in_place.calls))

# The four ghosts on 2026-08-31: listed by `mount`, mount points that do not
# resolve, and unmountable because the snapshot is already attached. They are
# macOS's own state; this script reports them and does not try to clear them.
os_mount_ghost = MountTableRunner([
    ("test -d", (1, "", "")),
    ("mount_apfs -o ro -s com.apple.TimeMachine.2026-08-30-124711",
     (75, "", "mount_apfs: volume could not be mounted: Resource busy\n")),
    LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")),
], MOUNT_LISTING)
report = finder.search_local_snapshots(REAPED, "/repo", os_mount_ghost)
check("a snapshot that is neither readable in place nor mountable is UNAVAILABLE, quoting mount_apfs",
      report.status == UNAVAILABLE
      and any(l == "could not search com.apple.TimeMachine.2026-08-30-124711.local — mount_apfs exited 75: "
                   "mount_apfs: volume could not be mounted: Resource busy" for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and nothing is done to clear macOS's own mount of it",
      not any(c.startswith("diskutil unmount " + STALE_OS_MOUNT) for c in os_mount_ghost.calls),
      str(os_mount_ghost.calls))
# It is the only unsearchable one here, and macOS holds it, so no command can
# work — saying that beats handing over a mount_apfs whose refusal is quoted two
# lines above it.
check("... and no unrunnable command is offered for a snapshot that cannot be mounted twice",
      report.recovery == [] and any("mount_apfs cannot open a snapshot twice" in l for l in report.lines),
      "%s %s" % (report.lines, report.recovery))

# A MOUNT POINT THIS SCRIPT ITSELF LEFT OCCUPIED, which is the state finding 2
# above creates and a killed run creates just as easily. It is not macOS's
# mount and must not be reported as one. Under the old /tmp spelling of the
# constant the two never compared equal — `mount` prints the resolved
# /private/tmp form, observed on this Mac as
# `com.apple.TimeMachine.2026-08-12-202035.backup@/dev/disk5s2 on
# /private/tmp/nedschorus-backup-readonly-mount (apfs, ...)` — so the leftover
# was filed as one macOS holds, the report said "nothing to mount, nothing to
# release", and every later run searched 1 snapshot of 17 (PR #222, finding 1).
OCCUPIED_LISTING = (
    "/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)\n"
    "com.apple.TimeMachine.2026-08-30-124711.local@/dev/disk3s5 on %s "
    "(apfs, local, read-only, journaled, nobrowse, protect)\n" % MOUNT_POINT)

def occupied_runner(occupier_has_it):
    """The two snapshots not on the mount point are refused with the real 77."""
    return MountTableRunner([
        ("test -d " + MOUNT_POINT, (0, "", "")),
        ("test -e " + MOUNT_POINT, (0, "", "") if occupier_has_it else (1, "", "")),
        ("mount_apfs", (77, "", "mount_apfs: volume could not be mounted: Operation not permitted\n")),
        LISTS_SNAPSHOTS,
    ], OCCUPIED_LISTING)

occupied = occupied_runner(occupier_has_it=False)
report = finder.search_local_snapshots(REAPED, "/repo", occupied)
check("a mount point occupied before the walk started is named, with what is on it",
      any(l.startswith("the mount point " + MOUNT_POINT + " already had "
                       "com.apple.TimeMachine.2026-08-30-124711.local on it when this run started")
          for l in report.lines),
      str(report.lines))
check("... and the first command handed back is the one that frees it",
      report.recovery and report.recovery[0] == "diskutil unmount " + MOUNT_POINT, str(report.recovery))
# The whole misreport: this script's own leftover called macOS's, with "nothing
# to mount, nothing to release" — the sentence that keeps the tool wedged.
check("... and it is NOT counted as one macOS already had mounted, because it is this script's",
      not any("read where macOS already had them mounted" in l for l in report.lines)
      and not any("nothing to mount, nothing to release" in c for c in report.recovery),
      "%s %s" % (report.lines, report.recovery))
check("... and the snapshots that could not be mounted past it are still UNAVAILABLE, not 'not found'",
      report.status == UNAVAILABLE, "%s %s" % (report.status, report.lines))
check("... and this run does not try to remove its own mount point, which the leftover still occupies",
      "rmdir " + MOUNT_POINT not in occupied.calls
      and not any(l.startswith("could not remove") for l in report.lines),
      "%s %s" % (occupied.calls, report.lines))

# The occupier is a perfectly good read-only mount of a real snapshot, so when
# the file is in it the answer is FOUND — and one command both takes the file
# out and clears the occupation. Clearing FIRST would unmount the tree the copy
# reads from.
occupied_hit = occupied_runner(occupier_has_it=True)
report = finder.search_local_snapshots(REAPED, "/repo", occupied_hit)
check("a hit inside the leftover mount is FOUND, copied straight out of it, and the mount left to release",
      report.status == FOUND
      and version_sources(report) == [("file", MOUNT_POINT + REAPED)]
      and report.recovery == ["diskutil unmount %s" % MOUNT_POINT],
      "%s %s %s" % (report.status, version_sources(report), report.recovery))

# The parameter gets the same normalisation as the constant, so a caller that
# spells it /tmp is not silently given the broken comparison back.
if os.path.realpath("/tmp") == "/private/tmp":
    tmp_spelled = occupied_runner(occupier_has_it=False)
    report = finder.search_local_snapshots(REAPED, "/repo", tmp_spelled,
                                           mount_point=MOUNT_POINT_TMP_SPELLING)
    check("a caller passing the /tmp spelling of the mount point gets the same answer",
          report.status == UNAVAILABLE
          and any(l.startswith("the mount point " + MOUNT_POINT + " already had ") for l in report.lines),
          "%s %s" % (report.status, report.lines))


# Mount points of other runs of this script. Each ID is longer than any real one, so it is no prefix of this
# run's own and a table entry naming it never answers for this run's mount point.
OTHER_RUNS_MOUNT_POINT = "/private/tmp/find-deleted-path-across-backups-local-snapshot-ro-900000001"
ENDED_RUNS_MOUNT_POINT = "/private/tmp/find-deleted-path-across-backups-local-snapshot-ro-900000002"
LIVE_RUN_PS = ("ps -p 900000001 -o command=", (0, "python3 scripts/find-deleted-path-across-backups.py notes.md\n", ""))
ENDED_RUN_PS = ("ps -p 900000002 -o command=", (1, "", ""))
NO_EMPTY_MOUNT_POINTS = ("find /private/tmp -maxdepth 1", (0, "", ""))
REMOVES_FINE = ("rmdir", (0, "", ""))

# Another live run's mount is never read: that run unmounts it when its own test is done, so a test here
# could find the tree gone and record a miss. Nor is it unmounted, which would break that run's search.
concurrent = MountTableRunner([
    LIVE_RUN_PS, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE,
    ("mount_apfs", (0, "", "")),
    RELEASES_FINE,
    ("test -e", (1, "", "")),
    LISTS_SNAPSHOTS,
], OCCUPIED_LISTING.replace(MOUNT_POINT, OTHER_RUNS_MOUNT_POINT))
report = finder.search_local_snapshots(REAPED, "/repo", concurrent)
check("a snapshot another live run has mounted is not read, and is not unmounted",
      not any(c.startswith("test ") and OTHER_RUNS_MOUNT_POINT + "/" in c + "/" for c in concurrent.calls)
      and not any(c == "diskutil unmount " + OTHER_RUNS_MOUNT_POINT for c in concurrent.calls)
      and not any(OTHER_RUNS_MOUNT_POINT in c for c in report.recovery),
      "%s %s" % (concurrent.calls, report.recovery))
check("... and it is reported as not searched, naming the run that holds it, never 'none of them has it'",
      report.status == UNAVAILABLE
      and any(l == "could not search com.apple.TimeMachine.2026-08-30-124711.local — mounted on %s, and "
                   "process 900000001, another run of this script, is still running" % OTHER_RUNS_MOUNT_POINT
              for l in report.lines)
      and any("run this search again then" in l for l in report.lines)
      and not any("macOS already has mounted" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and no mount command is offered for it, since mount_apfs cannot open it twice",
      not any("2026-08-30-124711" in c for c in report.recovery), str(report.recovery))

# A run killed between its mount_apfs and its diskutil unmount leaves the snapshot on its own mount point.
# The next run unmounts it itself, removes its empty mount point, and searches the snapshot on its own.
ended_listing = OCCUPIED_LISTING.replace(MOUNT_POINT, ENDED_RUNS_MOUNT_POINT)
ended = MountTableRunner([
    # Its directory still resolves, as it would if the rmdir after the unmount failed; it is empty now.
    ("test -d " + ENDED_RUNS_MOUNT_POINT, (0, "", "")),
    ENDED_RUN_PS, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE, MOUNTS_FINE, RELEASES_FINE,
    ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", ended)
check("a snapshot an ended run left mounted is unmounted by this run, then searched on this run's own mount",
      "diskutil unmount " + ENDED_RUNS_MOUNT_POINT in ended.calls
      and "rmdir " + ENDED_RUNS_MOUNT_POINT in ended.calls
      and any(c.startswith("mount_apfs") and "2026-08-30-124711" in c and c.endswith(MOUNT_POINT)
              for c in ended.calls)
      and report.status == NOT_FOUND,
      "%s %s" % (report.status, ended.calls))
check("... and the report names it as left by an ended run, never as one macOS already had mounted",
      any(l == "com.apple.TimeMachine.2026-08-30-124711.local was left mounted on %s by a run of this script "
               "that ended (process 900000002 has ended); this run unmounted it" % ENDED_RUNS_MOUNT_POINT
          for l in report.lines)
      and not any("macOS already had" in l for l in report.lines),
      str(report.lines))
check("... and this run removes its own empty mount point when it is done",
      ended.calls[-1] == "rmdir " + MOUNT_POINT and not any("could not remove" in l for l in report.lines),
      "%s %s" % (ended.calls, report.lines))

# A process ID can be given to another program once the run that had it ends.
reused = MountTableRunner([
    ("ps -p 900000002 -o command=", (0, "/usr/libexec/some-daemon\n", "")),
    NO_EMPTY_MOUNT_POINTS, REMOVES_FINE, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", reused)
check("a mount whose run's process ID now belongs to another program is cleared as an ended run's",
      "diskutil unmount " + ENDED_RUNS_MOUNT_POINT in reused.calls
      and any("process 900000002 has ended and its number now belongs to another program" in l for l in report.lines),
      "%s %s" % (reused.calls, report.lines))

ps_fails = MountTableRunner([
    ("ps -p 900000002 -o command=", (127, "", "ps: command not found\n")),
    NO_EMPTY_MOUNT_POINTS, REMOVES_FINE, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", ps_fails)
check("when ps cannot say whether the run still runs, its mount is left alone and the snapshot reported "
      "unsearched with ps's words",
      "diskutil unmount " + ENDED_RUNS_MOUNT_POINT not in ps_fails.calls
      and report.status == UNAVAILABLE
      and any("ps could not say whether process 900000002 still runs — ps exited 127: ps: command not found" in l
              for l in report.lines),
      "%s %s %s" % (ps_fails.calls, report.status, report.lines))

# ps exits 1 for a bad option too, saying so on stderr; only a silent 1 says the process has ended.
ps_refuses = MountTableRunner([
    ("ps -p 900000002 -o command=", (1, "", "ps: illegal option -- o\n")),
    NO_EMPTY_MOUNT_POINTS, REMOVES_FINE, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", ps_refuses)
check("when ps exits 1 with an error, the run is not taken as ended: its mount is left alone, with ps's words",
      "diskutil unmount " + ENDED_RUNS_MOUNT_POINT not in ps_refuses.calls
      and any("ps exited 1: ps: illegal option -- o" in l for l in report.lines),
      "%s %s %s" % (ps_refuses.calls, report.status, report.lines))

# An ended run's mount that will not release is not read in place: another run reclaiming it at the same
# time may finish unmounting it between this run's two tests, and an empty directory would read as a miss.
ended_stuck = MountTableRunner([
    ENDED_RUN_PS, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE,
    ("diskutil unmount " + ENDED_RUNS_MOUNT_POINT, (1, "", "Unmount failed: Resource busy\n")),
    ("test -d " + ENDED_RUNS_MOUNT_POINT, (0, "", "")),
    ("test -e " + ENDED_RUNS_MOUNT_POINT + "/", (1, "", "")),
    MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", ended_stuck)
check("an ended run's mount that will not unmount is not read, and its snapshot is reported not searched "
      "with the unmount's words",
      not any(c.startswith("test ") and ENDED_RUNS_MOUNT_POINT in c for c in ended_stuck.calls)
      and report.status == UNAVAILABLE
      and any(l == "could not search com.apple.TimeMachine.2026-08-30-124711.local — left mounted on %s by a "
                   "run of this script that ended (process 900000002 has ended), and diskutil unmount exited 1: "
                   "Unmount failed: Resource busy" % ENDED_RUNS_MOUNT_POINT for l in report.lines)
      and not any("macOS already had" in l for l in report.lines),
      "%s %s %s" % (report.status, report.lines, ended_stuck.calls))
check("... and the command that clears it is handed back, with no mount command for it",
      report.recovery == ["diskutil unmount " + ENDED_RUNS_MOUNT_POINT], str(report.recovery))

# Both cleanup failures are reported when this run's own mount also will not release: the ended run's mount
# keeps its own reason, not "not reached", so its clear command comes back explained.
ENDED_STUCK_LINE = ("could not search com.apple.TimeMachine.2026-08-30-124711.local — left mounted on %s by a "
                    "run of this script that ended (process 900000002 has ended), and diskutil unmount exited 1: "
                    "Unmount failed: Resource busy" % ENDED_RUNS_MOUNT_POINT)
OWN_STUCK = ("diskutil unmount " + MOUNT_POINT, (1, "", "Unmount of own failed: busy\n"))
both_stuck = MountTableRunner([
    ENDED_RUN_PS, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE,
    ("diskutil unmount " + ENDED_RUNS_MOUNT_POINT, (1, "", "Unmount failed: Resource busy\n")),
    OWN_STUCK, MOUNTS_FINE, ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", both_stuck)
check("an ended run's mount that will not unmount is reported with its own reason even after this run's "
      "own mount would not release",
      ENDED_STUCK_LINE in report.lines
      and any(l.startswith("could not search ") and "not reached: " in l and "Unmount of own failed: busy" in l
              for l in report.lines)
      and not any(" stayed mounted on " in l and not l.startswith("could not search ") for l in report.lines)
      and "diskutil unmount " + ENDED_RUNS_MOUNT_POINT in report.recovery,
      "%s %s" % (report.lines, report.recovery))

# With no later snapshot left to carry "not reached", this run's own failed release gets a line of its own.
two_snapshots = ("tmutil listlocalsnapshots", (0, "com.apple.TimeMachine.2026-08-31-124711.local\n"
                                                  "com.apple.TimeMachine.2026-08-30-124711.local\n", ""))
both_stuck_last = MountTableRunner([
    ENDED_RUN_PS, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE,
    ("diskutil unmount " + ENDED_RUNS_MOUNT_POINT, (1, "", "Unmount failed: Resource busy\n")),
    OWN_STUCK, MOUNTS_FINE, ("test -e", (1, "", "")), two_snapshots,
], ended_listing)
report = finder.search_local_snapshots(REAPED, "/repo", both_stuck_last)
check("... and when no snapshot is left to be not reached, both failures still get a line",
      ENDED_STUCK_LINE in report.lines
      and any(l.startswith("com.apple.TimeMachine.2026-08-31-124711.local stayed mounted on %s — " % MOUNT_POINT)
              and "Unmount of own failed: busy" in l for l in report.lines)
      and report.recovery == ["diskutil unmount " + MOUNT_POINT, "diskutil unmount " + ENDED_RUNS_MOUNT_POINT],
      "%s %s" % (report.lines, report.recovery))

# The clear for an ended run's stuck mount is handed back even when another snapshot, one macOS has mounted,
# holds the file and is copied straight out.
found_beside_stuck = MountTableRunner([
    ENDED_RUN_PS, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE,
    ("diskutil unmount " + ENDED_RUNS_MOUNT_POINT, (1, "", "Unmount failed: Resource busy\n")),
    ("test -d " + LIVE_OS_MOUNT, (0, "", "")),
    ("test -e " + LIVE_OS_MOUNT, (0, "", "")),
    MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")), LISTS_SNAPSHOTS,
], MOUNT_LISTING.replace(STALE_OS_MOUNT, ENDED_RUNS_MOUNT_POINT))
report = finder.search_local_snapshots(REAPED, "/repo", found_beside_stuck)
check("a hit read where macOS has it mounted still hands back the clear for an ended run's stuck mount",
      report.status == FOUND and version_sources(report) == [("file", LIVE_OS_MOUNT + REAPED)]
      and report.recovery == ["diskutil unmount " + ENDED_RUNS_MOUNT_POINT],
      "%s %s %s" % (report.status, version_sources(report), report.recovery))

# Every run before this one left its empty mount point behind; those of ended runs are removed.
LIVE_RUNS_EMPTY = "/private/tmp/find-deleted-path-across-backups-local-snapshot-ro-900000001"
ENDED_RUNS_EMPTY = "/private/tmp/find-deleted-path-across-backups-local-snapshot-ro-900000002"
sweep = FakeRunner([
    ("find /private/tmp -maxdepth 1", (0, "%s\n%s\n" % (LIVE_RUNS_EMPTY, ENDED_RUNS_EMPTY), "")),
    LIVE_RUN_PS, ENDED_RUN_PS, REMOVES_FINE, LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE,
    ("test -e", (1, "", "")),
])
report = finder.search_local_snapshots(REAPED, "/repo", sweep)
sweep_ps_fails = FakeRunner([
    ("find /private/tmp -maxdepth 1", (0, ENDED_RUNS_EMPTY + "\n", "")),
    ("ps -p 900000002 -o command=", (124, "", "timed out\n")),
    REMOVES_FINE, LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")),
])
report = finder.search_local_snapshots(REAPED, "/repo", sweep_ps_fails)
check("an empty mount point whose run ps cannot answer for is left in place, and the report says why",
      "rmdir " + ENDED_RUNS_EMPTY not in sweep_ps_fails.calls
      and any(l == "left the empty mount point %s in place, since ps could not say whether process 900000002 "
                   "still runs — ps exited 124: timed out" % ENDED_RUNS_EMPTY for l in report.lines),
      "%s %s" % (sweep_ps_fails.calls, report.lines))

check("an ended run's empty mount point is removed, and a live run's is left alone",
      "rmdir " + ENDED_RUNS_EMPTY in sweep.calls and "rmdir " + LIVE_RUNS_EMPTY not in sweep.calls,
      str(sweep.calls))

sweep_fails = FakeRunner([
    ("find /private/tmp -maxdepth 1", (0, ENDED_RUNS_EMPTY + "\n", "")),
    ENDED_RUN_PS, ("rmdir", (1, "", "rmdir: Operation not permitted\n")),
    LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")),
])
report = finder.search_local_snapshots(REAPED, "/repo", sweep_fails)
check("an empty mount point that cannot be removed is named with rmdir's words, and the search goes on",
      any(l == "could not remove an ended run's empty mount point %s — rmdir exited 1: rmdir: Operation not "
               "permitted" % ENDED_RUNS_EMPTY for l in report.lines)
      and any(l == "could not remove this run's own empty mount point %s — rmdir exited 1: rmdir: Operation "
                   "not permitted" % MOUNT_POINT for l in report.lines)
      and report.status == NOT_FOUND,
      "%s %s" % (report.status, report.lines))

find_fails = FakeRunner([
    ("find /private/tmp -maxdepth 1", (1, "", "find: /private/tmp: Permission denied\n")),
    REMOVES_FINE, LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")),
])
report = finder.search_local_snapshots(REAPED, "/repo", find_fails)
check("a find that cannot list the mount points is named with its words, and the search goes on",
      any(l == "could not look for empty mount points that ended runs left in /private/tmp — find exited 1: "
               "find: /private/tmp: Permission denied" for l in report.lines)
      and report.status == NOT_FOUND,
      "%s %s" % (report.status, report.lines))

stuck_keeps_dir = ReleaseFailsRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, NO_EMPTY_MOUNT_POINTS, REMOVES_FINE,
                                      ("test -e", (1, "", ""))])
finder.search_local_snapshots(REAPED, "/repo", stuck_keeps_dir)
check("a mount point this run could not unmount is not removed, since it is not empty",
      "rmdir " + MOUNT_POINT not in stuck_keeps_dir.calls, str(stuck_keeps_dir.calls))

# But when something unsearchable IS still mountable, that is the one to offer.
mixed_unreachable = MountTableRunner([
    ("test -d", (1, "", "")),
    ("mount_apfs -o ro -s com.apple.TimeMachine.2026-08-30-124711",
     (75, "", "mount_apfs: volume could not be mounted: Resource busy\n")),
    ("mount_apfs -o ro -s com.apple.TimeMachine.2026-08-31-105031",
     (77, "", "mount_apfs: volume could not be mounted: Operation not permitted\n")),
    LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")),
], MOUNT_LISTING)
report = finder.search_local_snapshots(REAPED, "/repo", mixed_unreachable)
check("the command handed back names a snapshot that can still be mounted, not one macOS holds",
      report.status == UNAVAILABLE and report.recovery
      and "com.apple.TimeMachine.2026-08-31-105031.local" in report.recovery[0]
      and "com.apple.TimeMachine.2026-08-30-124711" not in report.recovery[0],
      "%s %s" % (report.lines, report.recovery))

mount_unreadable = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", ""))])
report = finder.search_local_snapshots(REAPED, "/repo", mount_unreadable)
check("a `mount` that cannot be read costs nothing: every snapshot is opened by this script instead",
      report.status == NOT_FOUND
      and sum(1 for c in mount_unreadable.calls if c.startswith("mount_apfs")) == 3
      and not any("read where macOS already had them mounted" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

local_no_tmutil = FakeRunner([("tmutil listlocalsnapshots", (127, "", "tmutil: not found on this machine"))])
report = finder.search_local_snapshots(REAPED, "/repo", local_no_tmutil)
check("a machine without tmutil is UNAVAILABLE carrying its words, not NOT FOUND",
      report.status == UNAVAILABLE and any("not found on this machine" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and nothing was mounted on it",
      not any(c.startswith("mount_apfs") for c in local_no_tmutil.calls), str(local_no_tmutil.calls))

local_none_kept = FakeRunner([
    ("tmutil listlocalsnapshots", (0, "Snapshots for volume group containing disk /System/Volumes/Data:\n"
                                      "com.apple.os.update-MSUPrepareUpdate\n", "")),
])
report = finder.search_local_snapshots(REAPED, "/repo", local_none_kept)
check("a Mac keeping no local snapshots is UNAVAILABLE and says the retention is about a day",
      report.status == UNAVAILABLE and any("retains no local snapshots" in l for l in report.lines)
      and any("roughly a day" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# A `test -e` needs a known path. Locating a bare filename inside a snapshot
# needs a find over the whole volume, which this version runs on neither
# snapshot surface, so the surface says so rather than searching nothing.
local_fragment = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (0, "", ""))])
report = finder.search_local_snapshots("dispositions.md", "/repo", local_fragment)
check("a bare filename is UNAVAILABLE naming the fan-out this version does not run",
      report.status == UNAVAILABLE and any("bare filename" in l and "fan-out" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and it points at the surfaces that do answer a bare filename",
      any("git, transcripts and Timeshift" in l for l in report.lines), str(report.lines))
check("... and no snapshot was mounted to answer it",
      not any(c.startswith("mount_apfs") for c in local_fragment.calls), str(local_fragment.calls))

local_no_repo = FakeRunner([LISTS_SNAPSHOTS, ("rev-parse --show-toplevel", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
report = finder.search_local_snapshots("docs/a/b.md", "/not-a-repo", local_no_repo)
check("a relative path with no repository to resolve it against is UNAVAILABLE, not NOT FOUND",
      report.status == UNAVAILABLE and any("no top level to resolve it against" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# git translates "not a git repository" for a user whose locale is not English, so the run sets LC_ALL=C.
with tempfile.TemporaryDirectory() as stand_in_bin:
    with open(os.path.join(stand_in_bin, "git"), "w") as stand_in:
        stand_in.write('#!/bin/sh\nif [ "$LC_ALL" = C ]; then echo "fatal: not a git repository (or any of the parent directories): .git" >&2; '
                       'else echo "fatal: kein Git-Repository" >&2; fi\nexit 128\n')
    os.chmod(os.path.join(stand_in_bin, "git"), 0o755)
    path_before, locale_before = os.environ["PATH"], os.environ.get("LC_ALL")
    os.environ["PATH"] = stand_in_bin + os.pathsep + path_before
    os.environ["LC_ALL"] = "de_DE.UTF-8"
    try:
        _, translated_lines = finder._local_snapshot_probe_path("docs/a/b.md", stand_in_bin, finder.run_command)
    finally:
        os.environ["PATH"] = path_before
        if locale_before is None:
            del os.environ["LC_ALL"]
        else:
            os.environ["LC_ALL"] = locale_before
check("a user whose locale is not English still gets 'not a git repository', not a git failure",
      any("no top level to resolve it against" in l for l in translated_lines), str(translated_lines))

local_top_level_fails = FakeRunner([
    LISTS_SNAPSHOTS, ("rev-parse --show-toplevel", (128, "", "fatal: unable to read index\n"))])
report = finder.search_local_snapshots("docs/a/b.md", "/repo", local_top_level_fails)
check("a top-level lookup git fails is reported with git's words, not as 'not a git repository'",
      report.status == UNAVAILABLE and any("unable to read index" in l for l in report.lines)
      and not any("not a git repository" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

local_relative = FakeRunner([
    LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE,
    ("rev-parse --show-toplevel", (0, "/private/repos/nedschorus\n", "")),
    ("test -e", (1, "", "")),
])
report = finder.search_local_snapshots("docs/a/b.md", "/private/repos/nedschorus", local_relative)
check("a repo-relative path is resolved against the repository's top level before it is tested",
      any(l == "tested /private/repos/nedschorus/docs/a/b.md inside each" for l in report.lines),
      str(report.lines))
check("... and a miss on it names the place tested, since a fragment would have meant another",
      report.status == NOT_FOUND and any("read as a path relative to the repository" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# /tmp, /etc and /var are symlinks living on the SYSTEM volume, and a snapshot
# of the DATA volume has no such entries at its root, so an unnormalised /tmp/x
# can never match a file that really is in there — a false NOT FOUND for exactly
# the scratchpad files this surface exists to recover. A symlink built here pins
# the normalisation without depending on any machine's own layout.
with tempfile.TemporaryDirectory() as tmp:
    Path(tmp, "real", "claude-501").mkdir(parents=True)
    os.symlink(str(Path(tmp, "real")), str(Path(tmp, "link")))
    symlinked = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", ""))])
    finder.search_local_snapshots(str(Path(tmp, "link", "claude-501", "gone.md")), "/repo", symlinked)
    expected = os.path.realpath(str(Path(tmp, "real", "claude-501", "gone.md")))
    check("a symlinked path is normalised before it is tested, the way /tmp must become /private/tmp",
          any(c == "test -e " + MOUNT_POINT + expected for c in symlinked.calls),
          "expected %s; got %s" % (expected, [c for c in symlinked.calls if c.startswith("test")]))

data_prefixed = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", ""))])
finder.search_local_snapshots("/System/Volumes/Data/Users/el/a/b.md", "/repo", data_prefixed)
check("the firmlink spelling /System/Volumes/Data/Users/... is tested as /Users/..., which is how a snapshot spells it",
      any(c == "test -e " + MOUNT_POINT + "/Users/el/a/b.md" for c in data_prefixed.calls),
      str([c for c in data_prefixed.calls if c.startswith("test")]))


class FakeVolumeRunner(FakeRunner):
    """Answers mount_apfs by pointing the mount point at a real directory tree.

    A table can only check the strings this surface builds. Running the mount,
    the test and the unmount against real trees is what catches a probe path
    assembled wrongly: a mounted snapshot carries the machine's own absolute
    layout at its root, so /private/tmp/x inside it is <mount point>/private/tmp/x,
    and an off-by-one there reports a file that is present as absent.
    """

    def __init__(self, table, volumes, mount_point):
        FakeRunner.__init__(self, table)
        self.volumes = volumes
        self.mount_point = mount_point

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if argv[0] in ("mkdir", "mount_apfs", "diskutil", "test"):
            self.calls.append(joined)
        if argv[0] == "mkdir":
            return (0, "", "")  # here the mount point is the symlink itself
        if argv[0] == "mount_apfs":
            snapshot = argv[argv.index("-s") + 1]
            if snapshot not in self.volumes:
                return (66, "", "mount_apfs: volume could not be mounted: No such file or directory\n")
            os.symlink(self.volumes[snapshot], self.mount_point)
            return (0, "", "")
        if argv[0] == "diskutil":
            os.unlink(self.mount_point)
            return (0, "", "")
        if argv[0] == "test":
            return (0 if os.path.exists(argv[2]) else 1, "", "")
        return FakeRunner.__call__(self, argv, timeout, cwd)


with tempfile.TemporaryDirectory() as tmp:
    NEWEST = "com.apple.TimeMachine.2026-08-31-115113.local"
    MIDDLE = "com.apple.TimeMachine.2026-08-31-105031.local"
    OLDEST = "com.apple.TimeMachine.2026-08-30-124711.local"
    volumes = {}
    for name in (NEWEST, MIDDLE, OLDEST):
        Path(tmp, name, "Users", "el").mkdir(parents=True)
        volumes[name] = str(Path(tmp, name))
    # The file was written after the oldest snapshot was taken, so only the two
    # newer trees hold it — the shape of "reaped an hour ago".
    for name in (NEWEST, MIDDLE):
        inside = Path(tmp, name, "private", "tmp", "claude-501", "w")
        inside.mkdir(parents=True)
        Path(inside, "reaped.md").write_text("the content that was reaped\n")
    mount_point = str(Path(tmp, "mount-point"))

    def local_snapshots(wanted, only=None):
        kept = volumes if only is None else {name: volumes[name] for name in only}
        runner = FakeVolumeRunner([LISTS_SNAPSHOTS], kept, mount_point)
        return finder.search_local_snapshots(wanted, "/repo", runner, mount_point=mount_point), runner

    report, runner = local_snapshots("/private/tmp/claude-501/w/reaped.md")
    check("local snapshots, real trees: a scratchpad file is FOUND in the snapshots that have it",
          report.status == FOUND and any(l.startswith("2 snapshot(s) still have it") for l in report.lines)
          and any(l.strip() == NEWEST for l in report.lines),
          "%s %s" % (report.status, report.lines))
    check("local snapshots, real trees: the snapshot taken before it was written is searched, not skipped",
          any(l.startswith("3 local snapshot(s) retained, 3 searched") for l in report.lines), str(report.lines))
    check("local snapshots, real trees: the mount point is released after a hit",
          not os.path.lexists(mount_point), mount_point)

    report, runner = local_snapshots("/private/tmp/claude-501/w/never-written.md")
    check("local snapshots, real trees: a file in none of them is NOT FOUND after every one was opened",
          report.status == NOT_FOUND and sum(1 for c in runner.calls if c.startswith("mount_apfs")) == 3,
          "%s %s" % (report.status, report.lines))
    check("local snapshots, real trees: the mount point is released after a miss too",
          not os.path.lexists(mount_point), mount_point)

    report, runner = local_snapshots("/private/tmp/claude-501/w/reaped.md", only=[NEWEST])
    check("local snapshots, real trees: snapshots that would not open are reported even beside a hit",
          report.status == FOUND and any(l.startswith("could not search") for l in report.lines),
          "%s %s" % (report.status, report.lines))
    check("local snapshots, real trees: a refused mount leaves nothing mounted behind",
          not os.path.lexists(mount_point), mount_point)

# The log-store is on the box and nowhere else, so on the box itself the
# default root exists and the surface would read it in place. Every case that
# is not about the log-store names a root that exists on neither machine, so
# the suite gives one answer wherever it runs.
NO_LOG_STORE_ON_THIS_MACHINE = "/nonexistent-log-store-for-find-deleted-path-tests"

# Order and the skip flag. The design ruled local snapshots first: no network,
# no privilege, and they answer "I deleted it minutes ago" outright.
#
# These two cases run before the file settles which machine it is on (further
# down), so each names the Mac itself. Left to the machine's own answer, a run
# on ned-box walked the real log-store copy of the Mac's transcripts, 3,235
# files on 2026-09-30. While they run the machine answers ned-box, so a case
# that stops naming the Mac fails on either machine, not only on the box.
running_on_ned_box_before_the_order_cases = getattr(finder, "running_on_ned_box", None)
finder.running_on_ned_box = lambda: True
mac_transcripts_copies_walked = []
newest_transcript_write_before_the_order_cases = getattr(finder, "_newest_transcript_write", None)
if newest_transcript_write_before_the_order_cases is not None:
    finder._newest_transcript_write = lambda copy_dir: mac_transcripts_copies_walked.append(str(copy_dir))

skip_local = FakeRunner([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
reports = finder.build_report("a/b.md", "/not-a-repo", "/nonexistent-transcripts", "",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"localsnapshots", "box", "timemachine"}, runner=skip_local, on_ned_box=False,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
skip_local_report_lines = [line for r in reports for line in r.lines]
check("--skip localsnapshots drops the surface and lists no snapshots",
      not any(r.surface == "local snapshots" for r in reports)
      and not any("listlocalsnapshots" in c for c in skip_local.calls),
      "%s %s" % ([r.surface for r in reports], skip_local.calls))

order_probe = FakeRunner([LISTS_SNAPSHOTS, MOUNTS_FINE, RELEASES_FINE, ("test -e", (1, "", "")),
                          ("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
reports = finder.build_report("/private/tmp/x/b.md", "/not-a-repo", "/nonexistent-transcripts", "",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"box", "timemachine"}, runner=order_probe, on_ned_box=False,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
order_probe_report_lines = [line for r in reports for line in r.lines]
check("local snapshots are searched first, before git",
      [r.surface for r in reports][:2] == ["local snapshots", "git"], str([r.surface for r in reports]))
check("... and without waiting on a date hint from git, which they take none of",
      order_probe.calls.index("tmutil listlocalsnapshots /System/Volumes/Data")
      < order_probe.calls.index("git -C /not-a-repo rev-parse --git-dir"),
      str(order_probe.calls))

mac_transcripts_copy_under_log_store = os.path.join(
    *getattr(finder, "MAC_TRANSCRIPTS_COPY_UNDER_LOG_STORE", ("agent-session-files-by-machine", "mac", "projects")))
check("the two cases above name the Mac and a log-store root that exists on neither machine, "
      "so on ned-box neither reaches the log-store or its copy of the Mac's transcripts",
      not mac_transcripts_copies_walked
      and not any(mac_transcripts_copy_under_log_store in text or finder.DEFAULT_LOG_STORE_ROOT in text
                  for text in skip_local.calls + order_probe.calls
                  + skip_local_report_lines + order_probe_report_lines),
      "walked %s; calls %s; lines %s" % (mac_transcripts_copies_walked, skip_local.calls + order_probe.calls,
                                         skip_local_report_lines + order_probe_report_lines))
finder.running_on_ned_box = running_on_ned_box_before_the_order_cases
if newest_transcript_write_before_the_order_cases is not None:
    finder._newest_transcript_write = newest_transcript_write_before_the_order_cases

check("the report column is wide enough for 'local snapshots' to keep the statuses aligned",
      finder.SurfaceReport("local snapshots", FOUND).render().index(FOUND)
      == finder.SurfaceReport("git", FOUND).render().index(FOUND),
      finder.SurfaceReport("local snapshots", FOUND).render())

# --------------------------------------------------------------------------
# git
# --------------------------------------------------------------------------

# The shape of the motivating deletion. The commits that TOUCHED the path:
#   abc123def  2026-08-14  retire review records   (the deletion; tree lacks it)
#   feedface   2026-08-12  write it                (the last modification)
# The deletion's first parent, merge0123 (2026-08-14), touched nothing under
# the path and still holds it. "Last held" is that merge, not the modification.
# Both log formats are answered so an older walk gets real data too.
git_found = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "abc123def\n", "")),
    ("log --all --full-history --format=%H|%ad|%s",
     (0, "abc123def|2026-08-14|retire review records\nfeedface|2026-08-12|write it\n", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s",
     (0, "abc123def|merge0123|1786708800|2026-08-14|retire review records\n"
         "feedface|00000000|1786536000|2026-08-12|write it\n", "")),
    ("--date=short merge0123", (0, "1786701600|2026-08-14|merge seat branch\n", "")),
    ("ls-tree -z abc123def ", (0, "", "")),
    ("ls-tree -z merge0123 ", tree_holds_the_path),
    ("ls-tree -z feedface ", tree_holds_the_path),
])
report = finder.search_git("md-review-records/x/dispositions.md", "/repo", git_found)
check("git reports FOUND for a deleted path still in history", report.status == FOUND)
check("git hands back a version to copy and no command to run",
      [version.repo for version in report.versions] == ["/repo"] and report.recovery == [],
      "%s %s" % (version_sources(report), report.recovery))
check("git cites the deletion's parent, which held the file, not the last commit that modified it",
      git_sources(report) == ["merge0123:md-review-records/x/dispositions.md"],
      str(git_sources(report)))
check("... and names the copy for the commit and the file",
      [version.name for version in report.versions] == ["git-merge012-dispositions.md"],
      str([version.name for version in report.versions]))
check("git records the last date it HELD the file, not the last date it modified it",
      getattr(report, "newest_date_held", None) == "2026-08-14",
      "got %r; 2026-08-12 is the modification date, and a backup candidate chosen from it is one snapshot too old"
      % getattr(report, "newest_date_held", None))

# Codex finding d6e71ac99c39 on pull request 6597: git holds no x.md, only an unrelated docs/x.md that matches by its
# last component. The git report keeps it, but its date says nothing of x.md, so none is handed to Time Machine.
git_suffix_only = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "\n", "")),
    ("--name-only", (0, "docs/x.md\0", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s",
     (0, "feedface|00000000|1786536000|2026-07-20|write docs/x.md\n", "")),
    ("ls-tree -z feedface ", tree_holds_the_path),
])
report = finder.search_git("x.md", "/repo", git_suffix_only)
check("git reports a path matched only by its last components, but records no date for it",
      report.status == FOUND and git_sources(report) == ["feedface:docs/x.md"]
      and getattr(report, "newest_date_held", "unset") is None,
      "%s %s %r" % (report.status, git_sources(report), getattr(report, "newest_date_held", "unset")))

git_log_fails = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "abc123def\n", "")),
    ("log --all --full-history --format=%H|", (128, "", "fatal: bad object HEAD")),
])
report = finder.search_git("a/b.md", "/repo", git_log_fails)
check("a git log that fails mid-search is UNAVAILABLE with git's words, not NOT FOUND",
      report.status == UNAVAILABLE and any("bad object" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

git_absent = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "\n", "")),
    ("--name-only", (0, "docs/other.md\0README.md\0", "")),
])
report = finder.search_git("nowhere.md", "/repo", git_absent)
check("git reports NOT FOUND when no ref ever had the path", report.status == NOT_FOUND)

git_missing = FakeRunner([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
report = finder.search_git("x.md", "/tmp", git_missing)
check("a non-repo is UNAVAILABLE, not NOT FOUND", report.status == UNAVAILABLE)

# The deletion commit's own tree no longer holds the content; the walk must
# keep going back to a commit that does.
git_walks_back = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "deadbeef\n", "")),
    ("log --all --full-history --format=%H|%ad|%s",
     (0, "deadbeef|2026-08-14|delete it\nfeedface|2026-08-13|write it\n", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s",
     (0, "deadbeef|feedface|1786708800|2026-08-14|delete it\nfeedface|00000000|1786622400|2026-08-13|write it\n", "")),
    ("--date=short feedface", (0, "1786622400|2026-08-13|write it\n", "")),
    ("ls-tree -z deadbeef ", (0, "", "")),
    ("ls-tree -z feedface ", tree_holds_the_path),
])
report = finder.search_git("a/b.md", "/repo", git_walks_back)
check("git skips the deleting commit and cites one whose tree has the blob",
      report.status == FOUND and any("feedface" in c for c in git_sources(report)),
      str(git_sources(report)))
check("... and the date it records is that commit's, not the deletion's",
      getattr(report, "newest_date_held", None) == "2026-08-13",
      repr(getattr(report, "newest_date_held", None)))

# The documented absolute-path form. `git log` accepts an absolute pathspec,
# so the fast path succeeded and returned the absolute string; a tree lookup
# cannot address a path that way, so every commit failed the tree check and
# git said NOT FOUND for a file it had the whole time.
git_absolute = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", (0, "/repo\n", "")),
    ("log --all --full-history -1 --format=%H", (0, "abc123def\n", "")),
    ("log --all --full-history --format=%H|%ad|%s", (0, "abc123def|2026-08-14|retire review records\n", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s", (0, "abc123def|00000000|1786708800|2026-08-14|retire review records\n", "")),
    # Only the repo-relative form can be addressed in a tree.
    ("ls-tree -z abc123def -- md-review-records/x/dispositions.md", tree_holds_the_path),
])
report = finder.search_git("/repo/md-review-records/x/dispositions.md", "/repo", git_absolute)
check("an absolute path inside the repository is searched by its repo-relative form",
      report.status == FOUND and git_sources(report) == ["abc123def:md-review-records/x/dispositions.md"],
      "%s %s %s" % (report.status, report.lines, git_sources(report)))

git_outside = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", (0, "/repo\n", "")),
])
report = finder.search_git("/elsewhere/a/b.md", "/repo", git_outside)
check("an absolute path outside the repository is UNAVAILABLE with the re-run instruction, not NOT FOUND",
      report.status == UNAVAILABLE and any("outside /repo" in l for l in report.lines)
      and any("re-run with the path relative" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and git was not asked to search for it",
      not any(" log " in c for c in git_outside.calls), str(git_outside.calls))

# git cat-file -e exits 128 both for a path a tree lacks and for a git failure, so a broken repository read
# as "no tree holds it", NOT FOUND.
git_tree_lookup_fails = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "deadbeef\n", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s",
     (0, "deadbeef|feedface|1786708800|2026-08-14|delete it\n", "")),
    ("ls-tree -z", (128, "", "fatal: bad object deadbeef\n")),
])
report = finder.search_git("a/b.md", "/repo", git_tree_lookup_fails)
check("a tree lookup git fails is UNAVAILABLE with git's words, not NOT FOUND",
      report.status == UNAVAILABLE and any("bad object deadbeef" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# A top-level lookup that fails inside a repository is a git failure, not "outside the repository".
TOP_LEVEL_FAILS = ("rev-parse --show-toplevel", (128, "", "fatal: unable to read index\n"))
for query in ("a/b.md", "/repo/a/b.md"):
    git_top_level_fails = FakeRunner([("rev-parse --git-dir", (0, ".git\n", "")), TOP_LEVEL_FAILS])
    report = finder.search_git(query, "/repo", git_top_level_fails)
    check("git: a top-level lookup that fails for %s is UNAVAILABLE with git's words, and nothing is searched"
          % query,
          report.status == UNAVAILABLE and any("unable to read index" in l for l in report.lines)
          and not any(" log " in c for c in git_top_level_fails.calls),
          "%s %s %s" % (report.status, report.lines, git_top_level_fails.calls))


def git_fixture_repo(tmp):
    """A throwaway repository with a file that was modified, then merged past, then deleted.

        2026-08-10  A  add a/b.md
        2026-08-12  M  modify a/b.md            <- last commit that TOUCHED it
        2026-08-13  S  (side branch) add other.md
        2026-08-14  P  merge side into main     <- last commit whose TREE holds it
        2026-08-14  D  delete a/b.md
    """
    repo = Path(tmp, "repo")
    repo.mkdir()

    def git(*args, date=None):
        env = dict(os.environ)
        env.pop("GIT_DIR", None)
        if date:
            env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
        subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "user.name=fixture",
                        "-c", "user.email=fixture@example.com"] + list(args),
                       check=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    git("init", "-q", "-b", "main")
    Path(repo, "a").mkdir()
    Path(repo, "a", "b.md").write_text("v1\n")
    git("add", "a/b.md")
    git("commit", "-q", "-m", "add a/b.md", date="2026-08-10T10:00:00")
    Path(repo, "a", "b.md").write_text("v2\n")
    git("commit", "-q", "-am", "modify a/b.md", date="2026-08-12T10:00:00")
    git("checkout", "-q", "-b", "side")
    Path(repo, "other.md").write_text("side\n")
    git("add", "other.md")
    git("commit", "-q", "-m", "add other.md", date="2026-08-13T10:00:00")
    git("checkout", "-q", "main")
    git("merge", "-q", "--no-ff", "-m", "merge side", "side", date="2026-08-14T10:00:00")
    git("rm", "-q", "a/b.md")
    git("commit", "-q", "-m", "delete a/b.md", date="2026-08-14T12:00:00")
    return repo


with tempfile.TemporaryDirectory() as tmp:
    repo = git_fixture_repo(tmp)
    merge_sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "main^"],
                               check=True, stdout=subprocess.PIPE).stdout.decode().strip()
    report = finder.search_git("a/b.md", str(repo))
    check("real git: the commit cited is the merge whose tree last held the file",
          report.status == FOUND and git_sources(report) == ["%s:a/b.md" % merge_sha],
          "%s %s %s (merge is %s)" % (report.status, report.lines, git_sources(report), merge_sha[:9]))
    copied_report = finder.copy_found_versions(report)
    check("real git: this run copies the file, as the merge last held it, into the found-copies folder",
          len(copied_report.copied) == 1 and copied_report.copied[0].startswith(FOUND_COPIES_FOLDER + os.sep)
          and Path(copied_report.copied[0]).read_bytes() == b"v2\n"
          and any(l == "copied to %s" % copied_report.copied[0] for l in copied_report.lines),
          "%s %s" % (copied_report.copied, copied_report.lines))
    copied_again = finder.copy_found_versions(finder.search_git("a/b.md", str(repo)))
    check("real git: a second copy of the same version is written beside the first, never over it",
          len(copied_again.copied) == 1 and copied_again.copied[0] != copied_report.copied[0]
          and copied_again.copied[0].endswith("-2.md") and Path(copied_report.copied[0]).read_bytes() == b"v2\n",
          "%s %s" % (copied_again.copied, copied_report.copied))
    check("real git: the date recorded is the merge's, 2026-08-14, not the modification's 2026-08-12",
          getattr(report, "newest_date_held", None) == "2026-08-14",
          repr(getattr(report, "newest_date_held", None)))
    report = finder.search_git(str(Path(repo, "a", "b.md")), str(repo))
    check("real git: the absolute form of a deleted in-repo file is FOUND",
          report.status == FOUND and git_sources(report) and git_sources(report)[0].endswith(":a/b.md"),
          "%s %s %s" % (report.status, report.lines, git_sources(report)))
    report = finder.search_git("/definitely/elsewhere/a/b.md", str(repo))
    check("real git: an absolute path outside the repository is UNAVAILABLE",
          report.status == UNAVAILABLE, "%s %s" % (report.status, report.lines))

# git log --name-only without -z C-quotes a non-ASCII path, so a fragment of
# it matched nothing and the git surface said NOT FOUND for a file it held.
with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp, "non-ascii-repo")
    repo.mkdir()
    environment = dict(os.environ)
    environment.pop("GIT_DIR", None)
    environment.pop("GIT_WORK_TREE", None)

    def fixture_git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "user.name=fixture",
                        "-c", "user.email=fixture@example.com"] + list(args),
                       check=True, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    fixture_git("init", "-q", "-b", "main")
    Path(repo, "docs", "notes").mkdir(parents=True)
    Path(repo, "docs", "notes", "café.md").write_text("kept\n")
    fixture_git("add", "-A")
    fixture_git("commit", "-q", "-m", "add the notes")
    fixture_git("rm", "-q", "docs/notes/café.md")
    fixture_git("commit", "-q", "-m", "delete the notes")
    report = finder.search_git("notes/café.md", str(repo))
    check("real git: a fragment of a deleted non-ASCII path is FOUND",
          report.status == FOUND and git_sources(report)
          and git_sources(report)[0].endswith(":docs/notes/café.md"),
          "%s %s %s" % (report.status, report.lines, git_sources(report)))
    copied_report = finder.copy_found_versions(report)
    check("real git: ... and its copy keeps the non-ASCII name's letters it can, and the content",
          len(copied_report.copied) == 1 and Path(copied_report.copied[0]).read_bytes() == b"kept\n",
          "%s %s" % (copied_report.copied, copied_report.lines))

# --------------------------------------------------------------------------
# git reflog — commits no branch or tag reaches, which only a reflog names
# --------------------------------------------------------------------------


def git_clean(*args, cwd, date=None):
    """git with GIT_DIR and GIT_WORK_TREE removed, so a fixture cannot land in the live clone."""
    env = dict(os.environ)
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
    return subprocess.run(["git", "-C", str(cwd), "-c", "commit.gpgsign=false", "-c", "user.name=fixture",
                           "-c", "user.email=fixture@example.com"] + list(args),
                          check=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode()


def reflog_only_fixture(tmp):
    """Episode E11's shape: a draft committed in a seat's worktree, then its seat branch recreated.

        main:      base.md
        seat:      base.md + docs/drafts/pr-main-process-design.md   <- then `seat` is
                   deleted and recreated from main, so no ref reaches the draft
                   commit and only the seat WORKTREE's HEAD reflog names it.

    The search runs from the MAIN checkout, whose own HEAD reflog never saw the
    commit: git's --reflog must reach the other worktree's HEAD reflog, as it
    did in the 2026-09-23 measurement.
    """
    main = Path(tmp, "clone")
    main.mkdir()
    git_clean("init", "-q", "-b", "main", cwd=main)
    Path(main, "base.md").write_text("base\n")
    git_clean("add", "base.md", cwd=main)
    git_clean("commit", "-q", "-m", "base", cwd=main, date="2026-08-20T10:00:00")
    seat = Path(tmp, "seat-worktree")
    git_clean("worktree", "add", "-q", "-b", "seat", str(seat), cwd=main)
    Path(seat, "docs", "drafts").mkdir(parents=True)
    Path(seat, "docs", "drafts", "pr-main-process-design.md").write_text("the draft\n")
    git_clean("add", "docs/drafts/pr-main-process-design.md", cwd=seat)
    git_clean("commit", "-q", "-m", "draft the design", cwd=seat, date="2026-08-23T10:00:00")
    draft = git_clean("rev-parse", "HEAD", cwd=seat).strip()
    git_clean("checkout", "-q", "--detach", cwd=seat)
    git_clean("branch", "-q", "-D", "seat", cwd=seat)
    git_clean("checkout", "-q", "-b", "seat", "main", cwd=seat)
    return main, draft


with tempfile.TemporaryDirectory() as tmp:
    clone, draft_sha = reflog_only_fixture(tmp)
    reached_by_a_ref = git_clean("branch", "-a", "--contains", draft_sha, cwd=clone).strip()
    check("reflog fixture: no branch reaches the draft commit, so the case measures what it claims",
          reached_by_a_ref == "", repr(reached_by_a_ref))

    report = finder.search_git("docs/drafts/pr-main-process-design.md", str(clone))
    check("real git: the git surface cannot see a commit only a reflog names (the E11 miss)",
          report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))

    report = finder.search_git_reflog("docs/drafts/pr-main-process-design.md", str(clone))
    check("real git: the reflog surface FINDS it, from a checkout whose own HEAD reflog never named it",
          report.status == FOUND and report.surface == "git reflog"
          and git_sources(report) == ["%s:docs/drafts/pr-main-process-design.md" % draft_sha],
          "%s %s %s (draft is %s)" % (report.status, report.lines, git_sources(report), draft_sha[:9]))
    finder.copy_found_versions(report)
    check("real git: the reflog surface's version is copied with the file's content",
          len(report.copied) == 1 and Path(report.copied[0]).read_bytes() == b"the draft\n",
          "%s %s" % (report.copied, report.lines))
    check("real git: a reflog FOUND says the reflog entry will be pruned, so copy it out now",
          any("prunes reflog entries" in l for l in report.lines), str(report.lines))

    report = finder.search_git_reflog("pr-main-process-design.md", str(clone))
    check("real git: the reflog surface answers the bare-filename fragment by suffix",
          report.status == FOUND and any("docs/drafts/pr-main-process-design.md" == l for l in report.lines),
          "%s %s" % (report.status, report.lines))

    report = finder.search_git_reflog("base.md", str(clone))
    check("real git: a file every ref reaches is the git surface's, not the reflog surface's",
          report.status == NOT_FOUND, "%s %s %s" % (report.status, report.lines, report.recovery))


def reflog_only_deletion_fixture(tmp):
    """Two reflog-only commits that DELETE a path, one over a parent main reaches.

        main:    kept.md                 <- main's tip still holds kept.md
        gone:    kept.md removed         <- branch `gone` deleted: only a reflog names it
        draft:   + only-draft.md, then only-draft.md removed
                                         <- branch `draft` deleted: both commits reflog-only

    Review 5298465965 on PR 702: the deleting commit's parent holds the file,
    so the reflog surface fell back to it without asking whether a ref reaches
    it. For kept.md the parent is main's tip, which the git surface reports.
    For only-draft.md the parent is itself reflog-only, and is the answer.
    """
    repo = Path(tmp, "deletions")
    repo.mkdir()
    git_clean("init", "-q", "-b", "main", cwd=repo)
    Path(repo, "kept.md").write_text("kept\n")
    git_clean("add", "kept.md", cwd=repo)
    git_clean("commit", "-q", "-m", "keep it", cwd=repo, date="2026-08-20T10:00:00")
    main_tip = git_clean("rev-parse", "HEAD", cwd=repo).strip()
    git_clean("checkout", "-q", "-b", "gone", cwd=repo)
    git_clean("rm", "-q", "kept.md", cwd=repo)
    git_clean("commit", "-q", "-m", "drop kept.md", cwd=repo, date="2026-08-21T10:00:00")
    git_clean("checkout", "-q", "main", cwd=repo)
    git_clean("branch", "-q", "-D", "gone", cwd=repo)
    git_clean("checkout", "-q", "-b", "draft", cwd=repo)
    Path(repo, "only-draft.md").write_text("the only copy\n")
    git_clean("add", "only-draft.md", cwd=repo)
    git_clean("commit", "-q", "-m", "draft it", cwd=repo, date="2026-08-22T10:00:00")
    draft_holder = git_clean("rev-parse", "HEAD", cwd=repo).strip()
    git_clean("rm", "-q", "only-draft.md", cwd=repo)
    git_clean("commit", "-q", "-m", "drop the draft", cwd=repo, date="2026-08-23T10:00:00")
    git_clean("checkout", "-q", "main", cwd=repo)
    git_clean("branch", "-q", "-D", "draft", cwd=repo)
    return repo, main_tip, draft_holder


with tempfile.TemporaryDirectory() as tmp:
    repo, main_tip, draft_holder = reflog_only_deletion_fixture(tmp)
    reflog_only = git_clean("log", "--reflog", "--not", "--all", "--format=%s", cwd=repo).split("\n")
    check("deletion fixture: both deleting commits are reflog-only, so the cases measure what they claim",
          "drop kept.md" in reflog_only and "drop the draft" in reflog_only and "draft it" in reflog_only,
          repr(reflog_only))

    git_report = finder.search_git("kept.md", str(repo))
    report = finder.search_git_reflog("kept.md", str(repo))
    check("real git: a reflog-only deletion whose parent main reaches is NOT FOUND by the reflog surface",
          report.status == NOT_FOUND and not report.versions,
          "%s %s %s (main's tip is %s)" % (report.status, report.lines, git_sources(report), main_tip[:9]))
    check("real git: that parent is the git surface's to report, so the two surfaces never name one commit",
          git_report.status == FOUND and any(main_tip[:9] in r for r in git_sources(git_report))
          and not any(main_tip[:9] in r for r in git_sources(report)),
          "git %s %s / reflog %s" % (git_report.status, git_sources(git_report), git_sources(report)))
    check("real git: the reflog surface's NOT FOUND says the branch history is the git surface's",
          any("git surface" in l for l in report.lines), str(report.lines))

    report = finder.search_git_reflog("only-draft.md", str(repo))
    check("real git: a reflog-only deletion whose parent is reflog-only too is FOUND at that parent",
          report.status == FOUND and git_sources(report) == ["%s:only-draft.md" % draft_holder],
          "%s %s %s (holder is %s)" % (report.status, report.lines, git_sources(report), draft_holder[:9]))

reflog_git_fails = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --reflog --not --all", (128, "", "fatal: bad object refs/heads/broken")),
])
report = finder.search_git_reflog("a/b.md", "/repo", reflog_git_fails)
check("a reflog search whose git log fails is UNAVAILABLE with git's words, not NOT FOUND",
      report.status == UNAVAILABLE and any("bad object" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
report = finder.search_git_reflog("x.md", "/tmp", FakeRunner([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))]))
check("the reflog surface on a non-repo is UNAVAILABLE, not NOT FOUND",
      report.status == UNAVAILABLE and report.surface == "git reflog", "%s %s" % (report.status, report.lines))

# --------------------------------------------------------------------------
# a caller's git redirect variables — every command runs without them
# --------------------------------------------------------------------------

# Written out here rather than read from the program, so a name dropped from
# the program's list fails a case instead of shrinking what the cases check.
GIT_REDIRECT_VARIABLES_EXPECTED_DROPPED = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_COMMON_DIR", "GIT_ALTERNATE_OBJECT_DIRECTORIES")


@contextlib.contextmanager
def caller_environment_with(**variables):
    """This process's environment with `variables` set, as a caller's shell
    would hand them to the program; restored afterwards."""
    saved = {name: os.environ.get(name) for name in variables}
    os.environ.update(variables)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


with caller_environment_with(FIND_DELETED_PATH_TEST_UNRELATED_VARIABLE="kept",
                             **{name: "/caller/set/%s" % name for name in GIT_REDIRECT_VARIABLES_EXPECTED_DROPPED}):
    code, out, err = finder.run_command(
        [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"])
child_environment = json.loads(out) if code == 0 else {}
check("run_command: a command it starts sees none of the six git redirect variables its caller set",
      code == 0 and not [name for name in GIT_REDIRECT_VARIABLES_EXPECTED_DROPPED if name in child_environment],
      "exit %s, still set: %s %s" % (code, [n for n in GIT_REDIRECT_VARIABLES_EXPECTED_DROPPED
                                             if n in child_environment], err))
check("run_command: ... and it keeps the rest of its caller's environment",
      child_environment.get("FIND_DELETED_PATH_TEST_UNRELATED_VARIABLE") == "kept"
      and child_environment.get("PATH") == os.environ.get("PATH"),
      "%r %r" % (child_environment.get("FIND_DELETED_PATH_TEST_UNRELATED_VARIABLE"),
                 child_environment.get("PATH")))


def other_clone_fixture(tmp):
    """The clone a caller's redirect variable names instead of the one searched.
    No branch in it reaches a/b.md, but its reflog does: a commit that added
    a/b.md on a branch since deleted. Searched by mistake, it turns the reflog
    surface's NOT FOUND for the asked repository into a FOUND of this clone's
    commit, so the reflog case below can fail."""
    other = Path(tmp, "other-clone")
    other.mkdir()
    git_clean("init", "-q", "-b", "main", cwd=other)
    Path(other, "unrelated.md").write_text("unrelated\n")
    git_clean("add", "unrelated.md", cwd=other)
    git_clean("commit", "-q", "-m", "unrelated", cwd=other, date="2026-08-20T10:00:00")
    git_clean("checkout", "-q", "-b", "gone", cwd=other)
    Path(other, "a").mkdir()
    Path(other, "a", "b.md").write_text("the other clone's copy\n")
    git_clean("add", "a/b.md", cwd=other)
    git_clean("commit", "-q", "-m", "add a/b.md on a branch since deleted", cwd=other, date="2026-08-21T10:00:00")
    git_clean("checkout", "-q", "main", cwd=other)
    git_clean("branch", "-q", "-D", "gone", cwd=other)
    return other


with tempfile.TemporaryDirectory() as tmp:
    other = other_clone_fixture(tmp)
    report = finder.search_git_reflog("a/b.md", str(other))
    check("redirect fixture: the other clone's reflog alone holds a/b.md, so a search sent there by mistake "
          "FINDS it and the case below measures what it claims",
          report.status == FOUND, "%s %s" % (report.status, report.lines))

for variable in ("GIT_COMMON_DIR", "GIT_DIR"):
    with tempfile.TemporaryDirectory() as tmp:
        repo = git_fixture_repo(tmp)
        other = other_clone_fixture(tmp)
        with caller_environment_with(**{variable: str(Path(other, ".git"))}):
            report = finder.search_git("a/b.md", str(repo))
            reflog_report = finder.search_git_reflog("a/b.md", str(repo))
        check("real git: with %s naming another clone, the git surface still FINDS a file only the "
              "searched repository's history holds" % variable,
              report.status == FOUND and git_sources(report) and git_sources(report)[0].endswith(":a/b.md")
              and [version.repo for version in report.versions] == [os.path.realpath(repo)],
              "%s %s %s" % (report.status, report.lines, git_sources(report)))
        check("real git: with %s naming another clone, the reflog surface searches the repository asked "
              "about: NOT FOUND, because every ref there already reaches the file" % variable,
              reflog_report.status == NOT_FOUND, "%s %s" % (reflog_report.status, reflog_report.lines))

# The git copy runs in this process, so a caller's redirect variables must not send it to another clone.
for variable in ("GIT_COMMON_DIR", "GIT_DIR"):
    with tempfile.TemporaryDirectory() as tmp:
        repo = git_fixture_repo(tmp)
        other = other_clone_fixture(tmp)
        report = finder.search_git("a/b.md", str(repo))
        with caller_environment_with(**{variable: str(Path(other, ".git"))}):
            finder.copy_found_versions(report)
    check("real git: with %s naming another clone, this run copies the file as the searched repository "
          "last held it" % variable,
          len(report.copied) == 1 and Path(report.copied[0]).read_bytes() == b"v2\n",
          "%s %s" % (report.copied, report.lines))

# --------------------------------------------------------------------------
# transcripts
# --------------------------------------------------------------------------

transcripts_hit = FakeRunner([
    ("grep -rl", (0, "/home/x/.claude/projects/p/session.jsonl\n", "")),
    ("ssh", (0, "/home/nedlern/.claude/projects/p/box-session.jsonl\n", "")),
])
report = finder.search_transcripts("dispositions.md", "/nonexistent-dir", "nedlern@ned-box", transcripts_hit)
check("transcripts report FOUND on a box hit even when the Mac dir is absent",
      report.status == FOUND)
check("a transcript hit warns that the searcher's own session matches trivially",
      any("typed in it" in l for l in report.lines), str(report.lines))
check("an absent local transcripts dir is named, not silently skipped",
      any("does not exist" in line for line in report.lines), str(report.lines))

transcripts_box_down = FakeRunner([("ssh", (255, "", "ssh: connect to host ned-box port 22: No route to host\n"))])
report = finder.search_transcripts("x.md", "/nonexistent-dir", "nedlern@ned-box", transcripts_box_down)
check("an unreachable box is UNAVAILABLE, not NOT FOUND", report.status == UNAVAILABLE)

# The box grep runs for real, through a local bash, against a fake HOME. The
# first version was `grep ... 2>/dev/null | head -20`: a pipeline's status is
# its LAST command's, so a missing ~/.claude/projects came back as exit 0 and
# the report said it had searched it.
with tempfile.TemporaryDirectory() as tmp:
    mac_dir = Path(tmp, "mac-transcripts")
    mac_dir.mkdir()
    box_home = Path(tmp, "box-home")
    box_home.mkdir()

    box_no_dir = LocalShellRunner([], box_home)
    report = finder.search_transcripts("a/b.md", str(mac_dir), "nedlern@ned-box", box_no_dir)
    box_lines = [l for l in report.lines if l.startswith("ned-box (")]
    check("a box with no ~/.claude/projects says so, never 'searched ..., no transcript mentions it'",
          box_lines == ["ned-box (nedlern@ned-box): ~/.claude/projects does not exist there"],
          str(box_lines))
    box_script = [c for c in box_no_dir.calls if c.startswith("ssh")][0]
    check("the box grep is not piped, so its own exit status reaches the caller",
          "|" not in box_script, box_script)

    box_projects = Path(box_home, ".claude", "projects", "p")
    box_projects.mkdir(parents=True)
    Path(box_projects, "quiet.jsonl").write_text('{"text": "nothing relevant"}\n')
    box_empty = LocalShellRunner([], box_home)
    report = finder.search_transcripts("a/b.md", str(mac_dir), "nedlern@ned-box", box_empty)
    check("a box whose transcripts do not mention the path is searched and says so",
          any(l.startswith("ned-box (") and "no transcript mentions it" in l for l in report.lines),
          str(report.lines))

    Path(box_projects, "session.jsonl").write_text('{"text": "read a/b.md today"}\n')
    box_hit = LocalShellRunner([], box_home)
    report = finder.search_transcripts("a/b.md", str(mac_dir), "nedlern@ned-box", box_hit)
    check("a box transcript that mentions the path is FOUND with the file named",
          report.status == FOUND and any("session.jsonl" in l for l in report.lines),
          str(report.lines))

    # One half searched and empty, the other half unsearchable. NOT FOUND means
    # "genuinely searched and does not have it", which this surface cannot
    # claim; the summary must list it under "Could NOT search".
    box_quiet_mac_absent = LocalShellRunner([], box_home)
    Path(box_projects, "session.jsonl").unlink()
    report = finder.search_transcripts("a/b.md", "/nonexistent-transcripts", "nedlern@ned-box", box_quiet_mac_absent)
    check("Mac dir absent + box searched and empty is UNAVAILABLE, not NOT FOUND",
          report.status == UNAVAILABLE, "%s %s" % (report.status, report.lines))
    summary = finder.render("a/b.md", [report])
    check("... and the summary lists transcripts under 'Could NOT search'",
          "Could NOT search: transcripts" in summary, summary)

check("_combine: a mix of NOT FOUND and UNAVAILABLE is UNAVAILABLE",
      finder._combine([NOT_FOUND, UNAVAILABLE]) == UNAVAILABLE and finder._combine([UNAVAILABLE, NOT_FOUND]) == UNAVAILABLE)
check("_combine: all parts searched and empty is NOT FOUND",
      finder._combine([NOT_FOUND, NOT_FOUND]) == NOT_FOUND)
check("_combine: FOUND wins over everything",
      finder._combine([UNAVAILABLE, FOUND, NOT_FOUND]) == FOUND)

transcripts_box_grep_fails = FakeRunner([("ssh", (2, "", "grep: /home/nedlern/.claude/projects/p: Permission denied\n"))])
report = finder.search_transcripts("a/b.md", "/nonexistent-dir", "nedlern@ned-box", transcripts_box_grep_fails)
check("a box grep that fails is UNAVAILABLE and quotes grep",
      report.status == UNAVAILABLE and any("grep over ~/.claude/projects failed" in l and "Permission denied" in l
                                           for l in report.lines),
      str(report.lines))

# main() takes the log-store root from the environment, as its other roots
# do, so the cases below that run main() get NO_LOG_STORE_ON_THIS_MACHINE too.
os.environ["FIND_DELETED_PATH_LOG_STORE_ROOT"] = NO_LOG_STORE_ON_THIS_MACHINE

# Which machine this is decides whether the box's transcripts and Timeshift
# are searched over ssh (the Mac) or in place (the box itself). Every case
# below that is not about that choice takes the Mac's answer, so the suite
# gives one answer on either machine; the cases for the box set it themselves.
# Forcing the box's answer in the program broke exactly the two --skip cases
# that follow, so this line sits above them. getattr, so that this file still
# runs its cases against a program without the test, the way they were shown
# to fail without the change.
real_running_on_ned_box = getattr(finder, "running_on_ned_box", None)
finder.running_on_ned_box = lambda: False

# --skip box exists because the box is asleep; the first version still sent
# the transcripts grep over ssh (only the Timeshift call honoured the skip),
# so the flag bought nothing but a ConnectTimeout wait.
skip_box = FakeRunner([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
reports = finder.build_report("a/b.md", "/not-a-repo", "/nonexistent-transcripts", "nedlern@ned-box",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"box", "timemachine"}, runner=skip_box,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
check("--skip box sends nothing over ssh",
      not any(c.startswith("ssh") for c in skip_box.calls), str(skip_box.calls))
transcripts_report = [r for r in reports if r.surface == "transcripts"][0]
check("--skip box: the transcripts surface says its box half was not searched",
      any(l.startswith("ned-box: not searched") for l in transcripts_report.lines), str(transcripts_report.lines))
check("--skip box drops the Timeshift surface", not any(r.surface == "timeshift" for r in reports))
check("--skip box drops the log-store when it is not on this machine",
      not any(r.surface == "log-store" for r in reports), str([r.surface for r in reports]))

skip_timeshift = FakeRunner([
    ("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git")),
    ("ssh", (1, "", "")),
])
reports = finder.build_report("a/b.md", "/not-a-repo", "/nonexistent-transcripts", "nedlern@ned-box",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"timeshift", "timemachine"}, runner=skip_timeshift,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
check("--skip timeshift still greps the box's transcripts",
      sum(1 for c in skip_timeshift.calls if c.startswith("ssh") and ".claude/projects" in c) == 1 and
      not any(r.surface == "timeshift" for r in reports),
      str(skip_timeshift.calls))

# --------------------------------------------------------------------------
# timeshift on the box
# --------------------------------------------------------------------------

# Imported and loaded here rather than at the top: scripts/run-all-test-suites.py cites this file's line 793 by number.
import gzip  # noqa: E402
_list_writer_spec = importlib.util.spec_from_file_location(
    "timeshift_newest_snapshot_file_name_list_write",
    Path(__file__).resolve().with_name("timeshift-newest-snapshot-file-name-list-write.py"))
list_writer = importlib.util.module_from_spec(_list_writer_spec)
_list_writer_spec.loader.exec_module(list_writer)

timeshift_hit = FakeRunner([
    ("ssh", (0, "LISTED\x002026-08-14_11-35-50\x00" + "".join(
        "HIT\x00%s\x00%s\x00" % (path, path) for path in (
            "/mnt/backup/timeshift/snapshots/2026-08-14_11-35-50/localhost/home/nedlern/agents/seat-b/a/b.md",
            "/mnt/backup/timeshift/snapshots/2026-08-14_11-35-50/localhost/home/nedlern/Projects/nedsnodes/a/b.md")), "")),
])
report = finder.search_timeshift("a/b.md", "nedlern@ned-box", "/mnt/backup/timeshift/snapshots",
                                 finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY, timeshift_hit)
check("timeshift reports FOUND from the newest snapshot's list, and says it searched only that snapshot",
      report.status == FOUND and report.versions and "2026-08-14" in report.versions[0].source
      and any(l.startswith("searched only snapshot 2026-08-14_11-35-50 on nedlern@ned-box") for l in report.lines),
      "%s %s" % (version_sources(report), report.lines))

# A fake runner cannot execute the shell this builds, so these cases check its text.
list_probe = FakeRunner([("ssh", (0, "", ""))])
finder.search_timeshift("a/b.md", "nedlern@ned-box", "/root", "~/lists", list_probe)
generated = list_probe.calls[0]
check("a bare-name search reads the list under the box's own home, not this machine's",
      'list "$ROOT" "$HOME"/lists /a/b.md' in generated and os.path.expanduser("~") not in generated, generated)
check("a bare-name search runs no find over the snapshots' trees, and no zcat, which on macOS wants a .Z name",
      "find " not in generated and "zcat" not in generated, generated)

# The generated script runs for real against a fake snapshot tree and a list written by the list writer.
with tempfile.TemporaryDirectory() as tmp:
    box = Path(tmp, "box")
    snapshots = Path(box, "mnt", "backup", "timeshift", "snapshots")
    for snap in ("2026-08-13_10-00-00", "2026-08-14_11-35-50"):
        for seat in ("seat-a", "seats/s1"):
            records = Path(snapshots, snap, "localhost", seat, "md-review-records", "x")
            records.mkdir(parents=True)
            Path(records, "dispositions.md").write_text("eleven deferred findings\n")
        Path(snapshots, snap, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    Path(snapshots, "2026-08-13_10-00-00", "localhost", "seat-a", "only-in-the-older-snapshot.md").write_text("x\n")
    Path(snapshots, "2026-08-14_11-35-50", "localhost", "seat-a", "name with 'quote' and [glob].md").write_text("x\n")
    lists = Path(box, "lists")
    lists.mkdir()
    Path(snapshots, "2026-08-14_11-35-50", "localhost", "seat-a", "dir\nwith newline").mkdir()
    Path(snapshots, "2026-08-14_11-35-50", "localhost", "seat-a", "dir\nwith newline", "under.md").write_text("x\n")
    Path(snapshots, "2026-08-14_11-35-50", "localhost", "seat-a", "name\nwith newline.md").write_text("x\n")
    written = list_writer.write_list(str(snapshots), "2026-08-14_11-35-50", str(lists), ("/seat-a", "/seats/*"))

    def timeshift(wanted, root=str(snapshots), list_directory=str(lists)):
        runner = LocalShellRunner([], box)
        return finder.search_timeshift(wanted, "nedlern@ned-box", root, list_directory, runner)

    report = timeshift("md-review-records/x/dispositions.md")
    check("timeshift, real shell: the repo-relative form is FOUND in the newest snapshot's list",
          report.status == FOUND and report.versions and "2026-08-14" in report.versions[0].source
          and not any("2026-08-13" in l for l in report.lines), "%s %s" % (report.status, report.lines))
    report = timeshift("dispositions.md")
    check("timeshift, real shell: the documented fragment form is FOUND, under a seat-glob root too",
          report.status == FOUND and any("/seats/s1/" in l for l in report.lines), "%s %s" % (report.status, report.lines))
    report = timeshift("x/dispositions.md")
    check("timeshift, real shell: a two-component fragment is FOUND", report.status == FOUND, str(report.lines))
    report = timeshift("ispositions.md")
    check("timeshift, real shell: a partial component is NOT FOUND (suffix means whole components)",
          report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))
    report = timeshift("[glob].md")
    check("timeshift, real shell: a name holding glob and quote characters is matched as fixed text",
          report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))
    report = timeshift("name with 'quote' and [glob].md")
    check("timeshift, real shell: a name holding spaces, quotes and brackets is FOUND as written",
          report.status == FOUND, "%s %s" % (report.status, report.lines))
    for asked in ("under.md", "name\nwith newline.md"):
        report = timeshift(asked)
        check("timeshift, real shell: a listed path holding a newline is FOUND, asked as %r" % asked,
              report.status == FOUND and Path(report.versions[0].source).is_file(),
              "%s %s" % (report.status, report.lines))
    report = timeshift("only-in-the-older-snapshot.md")
    check("timeshift, real shell: a file only an older snapshot holds is NOT FOUND, and the line says only the "
          "newest snapshot was searched and how to search them all",
          report.status == NOT_FOUND and report.lines == [
              "searched only snapshot 2026-08-14_11-35-50 on nedlern@ned-box, from its file-name list; a full path, "
              "starting with /, searches every snapshot"], "%s %s" % (report.status, report.lines))
    report = timeshift("/seat-a/only-in-the-older-snapshot.md")
    check("timeshift, real shell: an absolute box path is tested exactly under every snapshot",
          report.status == FOUND and "2026-08-13" in report.versions[0].source, "%s %s" % (report.status, report.lines))
    report = timeshift("dispositions.md", root=str(Path(box, "no-such-root")))
    check("timeshift, real shell: a missing snapshot root is UNAVAILABLE",
          report.status == UNAVAILABLE and any("is the backup drive mounted" in l for l in report.lines),
          "%s %s" % (report.status, report.lines))
    Path(box, "empty-root", "2026-08-16_09-00-00", "localhost").mkdir(parents=True)
    report = timeshift("dispositions.md", root=str(Path(box, "empty-root")))
    check("timeshift, real shell: no list of a snapshot under the root is UNAVAILABLE, not NOT FOUND, and names the "
          "writer and the full-path search",
          report.status == UNAVAILABLE
          and report.lines[0] == "not searched — no snapshot under %s has its file-name list in %s on nedlern@ned-box "
                                 "yet" % (Path(box, "empty-root"), lists)
          and finder.TIMESHIFT_FILE_NAME_LIST_WRITE_PROGRAM_PATH in report.lines[1], "%s %s" % (report.status, report.lines))
    Path(snapshots, "2026-08-15_09-00-00", "localhost").mkdir(parents=True)
    Path(snapshots, "2026-08-15_09-00-00", finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    report = timeshift("md-review-records/x/dispositions.md")
    check("timeshift, real shell: while the newest complete snapshot has no list yet, the previous snapshot's list is "
          "read, and the report names that snapshot",
          report.status == FOUND and "2026-08-14" in report.versions[0].source
          and any(l.startswith("searched only snapshot 2026-08-14_11-35-50 ") for l in report.lines),
          "%s %s" % (report.status, report.lines))
    shutil.rmtree(Path(snapshots, "2026-08-15_09-00-00"))
    gone = Path(lists, "2026-08-16_09-00-00" + finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX)
    gone.write_bytes(gzip.compress(b""))
    report = timeshift("dispositions.md")
    check("timeshift, real shell: a list whose snapshot is gone is passed over for the newest one whose snapshot is "
          "there", report.status == FOUND and "2026-08-14" in report.versions[0].source,
          "%s %s" % (report.status, report.lines))
    gone.unlink()
    whole = Path(written).read_bytes()
    for name, damaged, words in (
            ("is empty", b"", "is empty"),
            ("is not gzip", b"not gzip", "Not a gzipped file"),
            ("is cut off", whole[:-10], "ended before the end-of-stream"),
            ("holds damaged data", whole[:20] + b"\xff" * 40 + whole[60:], "could not be read to its end"),
            ("ends inside a path", gzip.compress(gzip.decompress(whole)[:-1]), "ends inside a path"),
            ("names a path outside the snapshot root", gzip.compress(b"/live/dispositions.md\0"), "which is not under")):
        Path(written).write_bytes(damaged)
        report = timeshift("nowhere.md" if name == "ends inside a path" else "dispositions.md")
        check("timeshift, real shell: a list that %s is said not to have been read to its end, and is not NOT FOUND"
              % name, report.status != NOT_FOUND and any("could not be read to its end" in l for l in report.lines)
              and any(words in l for l in report.lines)
              and not any(l.startswith("searched only snapshot") for l in report.lines),
              "%s %s" % (report.status, report.lines))
        report = timeshift(["/seat-a/md-review-records/x/dispositions.md", "dispositions.md"])
        check("timeshift, real shell: a list that %s does not hide a full path's hit" % name,
              report.status == FOUND and any("so the rest of it was not searched for dispositions.md — " in l
                                             for l in report.lines)
              and not any("not looked up" in l for l in report.lines),
              "%s %s" % (report.status, report.lines))

# A full path, or a listed one, is resolved inside each snapshot: every FOUND names a file whose real path is under
# that snapshot, and the bytes recovered are the snapshot's, however the snapshot's own symlinks point.
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    box = Path(tmp, "box")
    box.mkdir()
    snapshots = Path(tmp, "snaps")
    snapshot = Path(snapshots, "2026-08-14_11-35-50")
    inside = Path(snapshot, "localhost")
    Path(snapshot).mkdir(parents=True)
    Path(snapshot, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    repo = tmp + "/live/repo"

    def live(path, text):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text)

    def held(path, text=None, link=None):
        """Put path into the snapshot, as a file holding text or as a symlink to link."""
        target = Path(str(inside) + path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if link is not None:
            os.symlink(link, target)
        else:
            target.write_text(text)

    def found_inside_the_snapshot(wanted, exact_path=None):
        report = finder.search_timeshift(wanted, "nedlern@ned-box", str(snapshots), str(Path(tmp, "lists")),
                                         LocalShellRunner([], box), **({"exact_path": exact_path} if exact_path else {}))
        if report.status != FOUND:
            return report.status, None, report.lines
        source = report.versions[0].source
        escaped = not os.path.realpath(source).startswith(str(snapshot) + "/")
        return FOUND, "ESCAPED " + Path(source).read_text() if escaped else Path(source).read_text(), report.lines

    live(repo + "/real/x.md", "LIVE")
    os.symlink(repo + "/real", repo + "/link")
    held(repo + "/link", link=repo + "/real")
    held(repo + "/real/x.md", "OLD")
    status, text, lines = found_inside_the_snapshot(repo + "/link/x.md")
    check("timeshift, real shell: a full path through an absolute symlink the snapshot holds too is FOUND at the "
          "snapshot's own copy", status == FOUND and text == "OLD", "%s %r %s" % (status, text, lines))

    live(repo + "/dir/x.md", "LIVE")
    live(tmp + "/elsewhere/x.md", "LIVE-ELSEWHERE")
    held(repo + "/dir", link=tmp + "/elsewhere")
    status, text, lines = found_inside_the_snapshot(repo + "/dir/x.md")
    check("timeshift, real shell: a directory that is real live but an absolute symlink in the snapshot, whose "
          "target the snapshot does not hold, is NOT FOUND, and nothing live is recovered",
          status == NOT_FOUND, "%s %r %s" % (status, text, lines))
    held(tmp + "/elsewhere/x.md", "SNAPSHOT-ELSEWHERE")
    status, text, lines = found_inside_the_snapshot(repo + "/dir/x.md")
    check("timeshift, real shell: the same symlink, with its target held in the snapshot, is FOUND at the "
          "snapshot's copy of the target", status == FOUND and text == "SNAPSHOT-ELSEWHERE",
          "%s %r %s" % (status, text, lines))

    live(repo + "/other/x.md", "LIVE")
    os.symlink(repo + "/other", repo + "/mirror")
    held(repo + "/mirror/x.md", "OLD-MIRROR")
    # Through main(): the finder, not only the probe, must hand Timeshift a path the snapshot can resolve.
    real_search_timeshift_for_main = finder.search_timeshift
    reports_from_main = []
    finder.search_timeshift = lambda wanted, host, root, lists, runner, **keywords: reports_from_main.append(
        real_search_timeshift_for_main(wanted, "nedlern@ned-box", str(snapshots), lists, LocalShellRunner([], box),
                                       **keywords)) or reports_from_main[-1]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            finder.main([repo + "/mirror/x.md", "--repo", repo, "--transcripts-dir", "/nonexistent",
                         "--found-copies-root", tmp + "/found", "--skip", "timemachine", "--skip", "localsnapshots",
                         "--skip", "git", "--skip", "reflog", "--skip", "logstore", "--skip", "transcripts"],
                        runner=FakeRunner([("rev-parse --show-toplevel", top_level_is_the_directory_given)]))
    finally:
        finder.search_timeshift = real_search_timeshift_for_main
    mirrored = reports_from_main[0] if reports_from_main else None
    check("timeshift, through main: a full path inside --repo through a live symlink, where the snapshot holds a "
          "real directory, is FOUND at the snapshot's file",
          mirrored is not None and mirrored.status == FOUND
          and Path(mirrored.versions[0].source).read_text() == "OLD-MIRROR",
          repr(mirrored and (mirrored.status, mirrored.lines)))

    live(tmp + "/target.md", "LIVE")
    held(repo + "/last.md", link=tmp + "/target.md")
    status, text, lines = found_inside_the_snapshot(repo + "/last.md")
    check("timeshift, real shell: a last component that is an absolute symlink in the snapshot is not followed "
          "out to the live target", status == NOT_FOUND, "%s %r %s" % (status, text, lines))

    live(tmp + "/escape/x.md", "LIVE")
    held(repo + "/up", link="../" * 40 + tmp.lstrip("/") + "/escape")
    status, text, lines = found_inside_the_snapshot(repo + "/up/x.md")
    check("timeshift, real shell: a relative symlink whose .. climbs above the snapshot's root stops at that root",
          status == NOT_FOUND, "%s %r %s" % (status, text, lines))

    held(repo + "/loop", link=repo + "/loop")
    started = time.monotonic()
    status, text, lines = found_inside_the_snapshot(repo + "/loop/x.md")
    check("timeshift, real shell: a symlink loop in the snapshot is NOT FOUND, and quickly",
          status == NOT_FOUND and time.monotonic() - started < 30, "%s %r %s" % (status, text, lines))

    live(tmp + "/outside/real/x.md", "LIVE")
    held(tmp + "/outside/link", link=tmp + "/outside-elsewhere")
    live(tmp + "/outside-elsewhere/x.md", "LIVE-OUTSIDE")
    status, text, lines = found_inside_the_snapshot(tmp + "/outside/link/x.md")
    check("timeshift, real shell: a full path outside any repository, through an absolute symlink in the snapshot, "
          "is not followed out to the live file", status == NOT_FOUND, "%s %r %s" % (status, text, lines))

    seat = tmp + "/seat-a"
    held(seat + "/README.md", "TOP")
    held(seat + "/nn-systems/cold-read/README.md", "NESTED")
    live(tmp + "/live-linked.md", "LIVE")
    held(seat + "/linked.md", link=tmp + "/live-linked.md")
    Path(tmp, "lists").mkdir()
    list_writer.write_list(str(snapshots), snapshot.name, str(Path(tmp, "lists")), (seat,))
    status, text, lines = found_inside_the_snapshot("README.md", exact_path=seat + "/README.md")
    check("timeshift, real shell: a repo-relative name the list matches in several directories recovers the exact "
          "path in --repo, not a nested file of the same name", status == FOUND and text == "TOP",
          "%s %r %s" % (status, text, lines))
    status, text, lines = found_inside_the_snapshot("linked.md")
    check("timeshift, real shell: a listed file that is an absolute symlink in the snapshot is not recovered from "
          "its live target", status == NOT_FOUND, "%s %r %s" % (status, text, lines))

# A path the snapshot resolves to is read whole: a shorter path, cut at a trailing space or at a character Python
# splits lines on, can be a symlink out to the live file. Bytes are read the way a found copy is.
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    box = Path(tmp, "box")
    box.mkdir()
    snapshots = Path(tmp, "snaps")
    lists = Path(tmp, "lists")
    lists.mkdir()
    older, newest = Path(snapshots, "2026-08-13_10-00-00"), Path(snapshots, "2026-08-14_11-35-50")
    for each in (older, newest):
        Path(each, "localhost").mkdir(parents=True)
        Path(each, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    live_secret = tmp + "/live/secret"
    Path(live_secret).parent.mkdir(parents=True)
    Path(live_secret).write_text("LIVE")

    def held_in(snapshot, path, text=None, link=None):
        target = Path(str(Path(snapshot, "localhost")) + path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if link is not None:
            os.symlink(link, target)
        else:
            target.write_text(text)

    def recovered(wanted, exact_path=None):
        report = finder.search_timeshift(wanted, "nedlern@ned-box", str(snapshots), str(lists),
                                         LocalShellRunner([], box), exact_path=exact_path)
        if report.status != FOUND:
            return report.status, None
        # The command the copy sends over ssh runs in a local bash, so its quoting of the whole path is tested.
        content, why = finder._version_bytes(report.versions[0],
                                             lambda argv: finder.fetch_bytes(["bash", "-c", argv[-1]]))
        return FOUND, content if content is not None else why

    held_in(newest, "/a/target ", "SNAP-ASKED")
    held_in(newest, "/a/target", link=live_secret)
    held_in(newest, "/a/plain.md", link="target ")
    check("timeshift, real shell: a full path whose snapshot symlink points to a name ending in a space recovers that "
          "name, not the shorter name, a symlink out to the live file",
          recovered("/a/plain.md") == (FOUND, b"SNAP-ASKED"), repr(recovered("/a/plain.md")))
    held_in(newest, "/b/foo", link=live_secret)
    for name, character in (("a newline", "\n"), ("a carriage return", "\r"), ("U+2028", " "),
                            ("\\x1c", "\x1c"), ("U+0085", "\x85")):
        held_in(newest, "/b/foo%sbar" % character, "SNAP-ASKED")
        check("timeshift, real shell: a full path holding %s is recovered whole, not cut to a symlink out to the live "
              "file" % name, recovered("/b/foo%sbar" % character) == (FOUND, b"SNAP-ASKED"),
              repr(recovered("/b/foo%sbar" % character)))
    seat = tmp + "/seat-a"
    held_in(newest, seat + "/t/real ", "SNAP-ASKED")
    held_in(newest, seat + "/t/real", link=live_secret)
    held_in(newest, seat + "/t/w.md", link="real ")
    list_writer.write_list(str(snapshots), newest.name, str(lists), (seat,))
    check("timeshift, real shell: a listed name whose snapshot symlink points to a name ending in a space recovers "
          "that name, not a symlink out to the live file", recovered("w.md") == (FOUND, b"SNAP-ASKED"),
          repr(recovered("w.md")))

    latin_name = os.fsdecode(b"caf\xe9.md")
    try:
        held_in(newest, seat + "/t/" + latin_name, "SNAP-LATIN")
    except OSError:
        print("SKIP  timeshift: this file system refuses a name that is not UTF-8, so no symlink can lead to one")
    else:
        held_in(newest, seat + "/t/to-latin.md", link=latin_name)
        list_writer.write_list(str(snapshots), newest.name, str(lists), (seat,))
        for asked in (seat + "/t/to-latin.md", "to-latin.md"):
            report = finder.search_timeshift(asked, "nedlern@ned-box", str(snapshots), str(lists),
                                             LocalShellRunner([], box))
            check("timeshift, real shell: %s, a symlink to a name that is not UTF-8, is UNAVAILABLE and says so"
                  % ("a full path" if asked.startswith("/") else "a listed name"), report.status == UNAVAILABLE
                  and any("leads to a name that is not UTF-8" in l and "caf\\udce9.md" in l for l in report.lines),
                  "%s %s" % (report.status, report.lines))
        report = finder.search_timeshift_after(
            finder.git_blob_id_of(b"SNAP-LATIN"), seat + "/t/to-latin.md",
            int(time.mktime(time.strptime("2026-08-14 11:00:00", "%Y-%m-%d %H:%M:%S")) * 1e9), "", str(snapshots),
            on_ned_box=True)
        check("blob id, real shell: a symlink to a name that is not UTF-8 is UNAVAILABLE and says so",
              report.status == UNAVAILABLE and any("leads to a name that is not UTF-8" in l for l in report.lines),
              "%s %s" % (report.status, report.lines))

    repo, other = tmp + "/repo", tmp + "/zz-other"
    held_in(newest, tmp + "/a-target.md", "SNAP-REPO")
    held_in(newest, repo + "/docs/y.md", link=tmp + "/a-target.md")
    held_in(newest, other + "/docs/y.md", "SNAP-OTHER")
    list_writer.write_list(str(snapshots), newest.name, str(lists), (repo, other))
    check("timeshift, real shell: a repo file that is a symlink in the snapshot still ranks as the exact path, over "
          "another checkout's file whose path sorts after its target's",
          recovered("docs/y.md", exact_path=repo + "/docs/y.md") == (FOUND, b"SNAP-REPO"),
          repr(recovered("docs/y.md", exact_path=repo + "/docs/y.md")))
    unlisted = tmp + "/worktrees/crfull"
    held_in(newest, unlisted + "/docs/z.md", "SNAP-REPO")
    held_in(newest, other + "/docs/z.md", "SNAP-OTHER")
    list_writer.write_list(str(snapshots), newest.name, str(lists), (repo, other))
    check("timeshift, real shell: a --repo outside the list's search roots still recovers its own copy, which the "
          "newest snapshot holds, over another checkout's listed one",
          recovered("docs/z.md", exact_path=unlisted + "/docs/z.md") == (FOUND, b"SNAP-REPO"),
          repr(recovered("docs/z.md", exact_path=unlisted + "/docs/z.md")))

    held_in(older, "/c/s.md", "SNAP-OLDER")
    shutil.rmtree(Path(newest, "localhost"))
    Path(tmp, "elsewhere", "localhost", "c").mkdir(parents=True)
    Path(tmp, "elsewhere", "localhost", "c", "s.md").write_text("LIVE")
    os.symlink(Path(tmp, "elsewhere", "localhost"), Path(newest, "localhost"))
    check("timeshift, real shell: a snapshot whose localhost is a symlink is not searched, so its live target is not "
          "recovered", recovered("/c/s.md") == (FOUND, b"SNAP-OLDER"), repr(recovered("/c/s.md")))
    os.symlink(Path(tmp, "elsewhere"), Path(snapshots, "2099-01-01_00-00-00"))
    Path(tmp, "elsewhere", finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    check("timeshift, real shell: a snapshot entry that is a symlink is not searched, so its live target is not "
          "recovered", recovered("/c/s.md") == (FOUND, b"SNAP-OLDER"), repr(recovered("/c/s.md")))
    list_writer.write_list(str(snapshots), older.name, str(lists), ("/c",))
    report = finder.search_timeshift("s.md", "nedlern@ned-box", str(snapshots), str(lists), LocalShellRunner([], box))
    check("timeshift, real shell: a bare-name search passes over symlinked snapshots for the newest real one, as the "
          "list writer does", report.status == FOUND and older.name in report.versions[0].source,
          "%s %s" % (report.status, report.lines))

# One path, resolved inside the snapshot on every route that reads one: each row fails when its route follows the
# snapshot's absolute symlink to the live tree. A live file present would be recovered; one deleted, NOT FOUND.
for live_present in (True, False):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        box, snapshots = Path(tmp, "box"), Path(tmp, "snaps")
        box.mkdir()
        inside = Path(snapshots, "2026-08-14_11-35-50", "localhost")
        live_target = Path(tmp, "live", "seat")
        live_target.mkdir(parents=True)
        if live_present:
            Path(live_target, "notes.md").write_text("LIVE")
        held_target = Path(str(inside) + str(live_target))
        held_target.mkdir(parents=True)
        Path(held_target, "notes.md").write_text("SNAP")
        held_link = Path(str(inside) + tmp, "repo", "link")
        held_link.parent.mkdir(parents=True)
        os.symlink(live_target, held_link)
        asked = tmp + "/repo/link/notes.md"
        os.makedirs(tmp + "/repo")
        runner = LocalShellRunner([], box)
        state = "with the live file %s" % ("present" if live_present else "deleted")
        seen = int(time.mktime(time.strptime("2026-08-14 11:00:00", "%Y-%m-%d %H:%M:%S")) * 1e9)
        for route, report in (
                ("a full path", finder.search_timeshift(asked, "nedlern@ned-box", str(snapshots), str(box), runner)),
                ("a full path beside another spelling", finder.search_timeshift(
                    [tmp + "/elsewhere.md", asked], "nedlern@ned-box", str(snapshots), str(box), runner)),
                ("a blob id, run on ned-box", finder.search_timeshift_after(
                    finder.git_blob_id_of(b"SNAP"), asked, seen, "", str(snapshots), on_ned_box=True))):
            source = report.versions[0].source if report.versions else None
            check("timeshift, real shell: %s through an absolute symlink is recovered from the snapshot, %s"
                  % (route, state), report.status == FOUND and source and Path(source).read_text() == "SNAP"
                  and os.path.realpath(source).startswith(str(snapshots) + "/"),
                  "%s %s %s" % (report.status, source, report.lines))
        if live_present:
            report = finder.search_timeshift_after(finder.git_blob_id_of(b"LIVE"), asked, seen, "", str(snapshots),
                                                   on_ned_box=True)
            check("blob id, real shell: the live file's own version is not found in the snapshot through its symlink",
                  report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))

# The spellings Timeshift searches for a full path in --repo, on the Mac and on ned-box, run through main().
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    box, snapshots, lists = Path(tmp, "box"), Path(tmp, "snaps"), Path(tmp, "lists")
    box.mkdir()
    lists.mkdir()
    snapshot = Path(snapshots, "2026-08-14_11-35-50")
    home = tmp + "/Users/ned"
    checkout = home + "/Projects/nedsnodes"
    os.makedirs(checkout)

    def held_at(path, text):
        target = Path(str(Path(snapshot, "localhost")) + path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    held_at("/home/nedlern/Projects/nedsnodes/docs/gone.md", "SNAP-GONE")
    held_at("/home/nedlern/agents/seat-a/scripts/only-a-seat-had.py", "SNAP-SEAT")
    # Sorts after the checkout's, so it is recovered whenever the exact path does not rank first.
    held_at("/home/nedlern/agents/seat-a/docs/gone.md", "SNAP-SEAT-GONE")
    Path(snapshot, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    list_writer.write_list(str(snapshots), snapshot.name, str(lists), finder.DEFAULT_BOX_SEARCH_ROOTS)

    def through_main(path, on_ned_box, repo=checkout, use_list=True):
        """Run main() for path with Timeshift alone searched; return its report and what main printed. The ssh a
        copy is read over runs its command in a local bash."""
        real_search, real_where, home_before = finder.search_timeshift, finder.running_on_ned_box, os.environ.get("HOME")
        real_fetch_bytes = finder.fetch_bytes
        finder.fetch_bytes = lambda argv: real_fetch_bytes(["bash", "-c", argv[-1]])
        reports, out = [], io.StringIO()
        finder.search_timeshift = lambda wanted, host, root, directory, runner, **keywords: reports.append(real_search(
            wanted, "nedlern@ned-box", str(snapshots), str(lists if use_list else box),
            finder.run_command if on_ned_box else LocalShellRunner([], box), **keywords)) or reports[-1]
        finder.running_on_ned_box = lambda hostname=None: on_ned_box
        os.environ["HOME"] = home
        try:
            with contextlib.redirect_stdout(out):
                code = finder.main([path, "--repo", repo, "--transcripts-dir", "/nonexistent",
                                    "--found-copies-root", tmp + "/found", "--skip", "timemachine", "--skip",
                                    "localsnapshots", "--skip", "git", "--skip", "reflog", "--skip", "logstore",
                                    "--skip", "transcripts"],
                                   runner=FakeRunner([("rev-parse --show-toplevel", (0, repo + "\n", ""))]))
        finally:
            finder.search_timeshift, finder.running_on_ned_box = real_search, real_where
            finder.fetch_bytes = real_fetch_bytes
            if home_before is None:
                del os.environ["HOME"]
            else:
                os.environ["HOME"] = home_before
        expected = {FOUND: finder.EXIT_FOUND, NOT_FOUND: finder.EXIT_NOT_FOUND_EVERYWHERE,
                    UNAVAILABLE: finder.EXIT_INCOMPLETE}[reports[0].status]
        check("timeshift, through main: %s exits %d for %s" % (path.replace(tmp, ""), expected, reports[0].status),
              code == expected, "exit %s %s" % (code, out.getvalue()))
        return reports[0], out.getvalue()

    def texts(report):
        """Return what the copies hold, in the order they were made."""
        return [Path(copied).read_text() for copied in report.copied]

    report, _ = through_main(checkout + "/docs/gone.md", on_ned_box=False)
    check("timeshift, through main: a Mac full path inside --repo is searched as ned-box spells it, and FOUND",
          report.status == FOUND and texts(report) == ["SNAP-GONE"], "%s %s" % (report.status, report.lines))
    report, _ = through_main(checkout + "/scripts/only-a-seat-had.py", on_ned_box=False)
    check("timeshift, through main: a Mac full path inside --repo that only another ned-box checkout held is FOUND "
          "from the list", report.status == FOUND and texts(report) == ["SNAP-SEAT"],
          "%s %s" % (report.status, report.lines))
    report, _ = through_main(checkout + "/docs/never-was.md", on_ned_box=False)
    check("timeshift, through main: a Mac full path no snapshot holds is NOT FOUND, naming what was searched",
          report.status == NOT_FOUND and report.lines == [
              "searched every snapshot under %s on nedlern@ned-box for /home/nedlern/Projects/"
              "nedsnodes/docs/never-was.md" % snapshots,
              "searched only snapshot 2026-08-14_11-35-50 on nedlern@ned-box, from its file-name list, for "
              "docs/never-was.md"], "%s %s" % (report.status, report.lines))
    report, _ = through_main(checkout + "/docs/never-was.md", on_ned_box=False, use_list=False)
    check("timeshift, through main: a Mac full path no snapshot holds, with no list yet, is UNAVAILABLE, not NOT "
          "FOUND", report.status == UNAVAILABLE and report.lines[0].startswith("docs/never-was.md not looked up"),
          "%s %s" % (report.status, report.lines))
    report, _ = through_main(checkout + "/docs/gone.md", on_ned_box=False, use_list=False)
    check("timeshift, through main: a Mac full path a snapshot holds is FOUND with no list, and says the list was "
          "not read", report.status == FOUND and texts(report) == ["SNAP-GONE"]
          and any(l.startswith("docs/gone.md not looked up") for l in report.lines), "%s" % report.lines)
    report, _ = through_main("docs/gone.md", on_ned_box=False)
    check("timeshift, through main: a repo-relative path on the Mac ranks its ned-box spelling as the exact path",
          report.status == FOUND and texts(report) == ["SNAP-GONE"], "%s %s" % (report.status, report.lines))
    held_at("/home/nedlern/notes/outside.md", "SNAP-OUTSIDE")
    report, _ = through_main(home + "/notes/outside.md", on_ned_box=False)
    check("timeshift, through main: a Mac full path outside --repo is FOUND at ned-box's spelling",
          report.status == FOUND and texts(report) == ["SNAP-OUTSIDE"], "%s %s" % (report.status, report.lines))

    # On ned-box, a live symlink made after the snapshot: the snapshot holds only the target.
    os.makedirs(checkout + "/other")
    os.symlink(checkout + "/other", checkout + "/mirror")
    held_at(checkout + "/other/x.md", "SNAP-TARGET")
    report, printed = through_main(checkout + "/mirror/x.md", on_ned_box=True)
    check("timeshift, through main: a full path through a live symlink, where the snapshot holds only the target's "
          "path, is FOUND there", report.status == FOUND and texts(report) == ["SNAP-TARGET"],
          "%s %s" % (report.status, report.lines))
    check("timeshift, through main: ... and the printed line, with git and the git reflog skipped, says only "
          "Timeshift searches the spelling as written",
          "mirror/x.md runs through a symlink, so this run searches other/x.md, where the symlink leads now. A copy "
          "saved before the symlink was made, under mirror/x.md, is searched only by Timeshift: git and the git "
          "reflog search the path as typed, without following its symlinks, and this run skips both." in printed, printed)
    held_at(checkout + "/mirror/x.md", "SNAP-TYPED")
    report, _ = through_main(checkout + "/mirror/x.md", on_ned_box=True)
    check("timeshift, through main: ... and where the snapshot holds a file under each, both are recovered, the one "
          "typed first, and the report names which copy is which",
          report.status == FOUND and texts(report) == ["SNAP-TYPED", "SNAP-TARGET"]
          and "copied below in this order: %s" % "; ".join(
              "%s from %s/localhost%s" % (checkout + name, snapshot, checkout + name)
              for name in ("/mirror/x.md", "/other/x.md")) in report.lines,
          "%s %s" % (report.status, report.lines))

# A path that cannot be looked at is not a miss, and a file on the way is.
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    box, snapshots = Path(tmp, "box"), Path(tmp, "snaps")
    box.mkdir()
    for name in ("2026-08-13_10-00-00", "2026-08-14_11-35-50"):
        Path(snapshots, name, "localhost", "d", "shut").mkdir(parents=True)
        Path(snapshots, name, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
        Path(snapshots, name, "localhost", "d", "other.md").write_text("OTHER")
        Path(snapshots, name, "localhost", "d", "notes.md").write_text("NOTES")
        Path(snapshots, name, "localhost", "d", "up.md").symlink_to("/d/notes.md/../other.md")
        for held_file in ("b.md", "a.md"):
            Path(snapshots, name, "localhost", "d", "shut", held_file).write_text("SHUT")

    class UnreadableSnapshotRunner(LocalShellRunner):
        """Runs the probe with lstat failing with an injected EACCES below d/shut, in the snapshots named."""

        def __init__(self, shut_in):
            super().__init__([], box)
            self.shut_in = shut_in

        def __call__(self, argv, timeout=None, cwd=None):
            shut_in = [str(Path(snapshots, name, "localhost", "d", "shut")) + "/" for name in self.shut_in]
            injected = ("import os, errno\nreal_lstat = os.lstat\ndef failing_lstat(path, *a, **k):\n"
                        "    if any(str(path).startswith(p) for p in %r):\n"
                        "        raise PermissionError(errno.EACCES, 'injected refusal', str(path))\n"
                        "    return real_lstat(path, *a, **k)\nos.lstat = failing_lstat\n" % (shut_in,))
            real = finder.TIMESHIFT_PATH_INSIDE_EACH_SNAPSHOT_RESOLVER
            return super().__call__([argument.replace(shlex.quote(real), shlex.quote(injected + real))
                                     for argument in argv], timeout=timeout, cwd=cwd)

    both = ("2026-08-13_10-00-00", "2026-08-14_11-35-50")
    report = finder.search_timeshift("/d/shut/a.md", "nedlern@ned-box", str(snapshots), str(box),
                                     UnreadableSnapshotRunner(both))
    check("timeshift, real shell: a directory on the way that cannot be searched makes a full path UNAVAILABLE, with "
          "the error, not NOT FOUND", report.status == UNAVAILABLE
          and any("injected refusal" in l for l in report.lines),
          "%s %s" % (report.status, report.lines))
    report = finder.search_timeshift("/d/shut/a.md", "nedlern@ned-box", str(snapshots), str(box),
                                     UnreadableSnapshotRunner(both[1:]))
    check("timeshift, real shell: a snapshot that cannot be searched does not hide another's copy, and the report "
          "says which error it met", report.status == FOUND and both[0] in report.versions[0].source
          and any("injected refusal" in l for l in report.lines), "%s %s" % (report.status, report.lines))
    lists = Path(tmp, "lists")
    lists.mkdir()
    list_writer.write_list(str(snapshots), both[1], str(lists), ("/d",))
    report = finder.search_timeshift("a.md", "nedlern@ned-box", str(snapshots), str(lists),
                                     UnreadableSnapshotRunner(both))
    check("timeshift, real shell: a listed path that cannot be looked at is UNAVAILABLE, not NOT FOUND",
          report.status == UNAVAILABLE and any("injected refusal" in l for l in report.lines),
          "%s %s" % (report.status, report.lines))

    class EveryModeFailsRunner(LocalShellRunner):
        def __call__(self, argv, timeout=None, cwd=None):
            real = finder.TIMESHIFT_PATH_INSIDE_EACH_SNAPSHOT_RESOLVER
            failing = "import sys\nif sys.argv[1] == 'every': sys.exit('injected resolver failure')\n"
            return super().__call__([argument.replace(shlex.quote(real), shlex.quote(failing + real))
                                     for argument in argv], timeout=timeout, cwd=cwd)

    report = finder.search_timeshift(["/d/other.md", "other.md"], "nedlern@ned-box", str(snapshots), str(lists),
                                     EveryModeFailsRunner([], box))
    check("timeshift, real shell: a resolver that fails on the full paths is UNAVAILABLE, not hidden by the list's "
          "lookup after it", report.status == UNAVAILABLE and any("injected resolver failure" in l
                                                                  for l in report.lines),
          "%s %s" % (report.status, report.lines))
    for name, asked in (("a query", "/d/notes.md/../other.md"), ("a symlink's target", "/d/up.md"),
                        ("a trailing slash on a file", "/d/notes.md/")):
        report = finder.search_timeshift(asked, "nedlern@ned-box", str(snapshots), str(box), LocalShellRunner([], box))
        check("timeshift, real shell: %s that runs through a regular file is NOT FOUND, as the path does not exist"
              % name, report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))

fetched_argv = []
finder._version_bytes(finder.FoundVersion("x", "box-file", "/snaps/s/localhost/a/b \n", host="nedlern@ned-box"),
                      lambda argv: fetched_argv.append(argv) or (0, b"", ""))
check("a Timeshift copy read over ssh cats the whole resolved path, trailing space and newline included",
      fetched_argv and fetched_argv[0][-1] == "cat -- " + shlex.quote("/snaps/s/localhost/a/b \n"), repr(fetched_argv))

timeshift_timeout = FakeRunner([("ssh", (124, "", "timed out after 120s: ssh ..."))])
report = finder.search_timeshift("a/b.md", "nedlern@ned-box", "/mnt/backup/timeshift/snapshots",
                                 finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY, timeshift_timeout)
check("a Timeshift search that times out is UNAVAILABLE, not 'searched every snapshot'",
      report.status == UNAVAILABLE and any("did not complete" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

timeshift_empty = FakeRunner([("ssh", (0, "", ""))])
report = finder.search_timeshift("/home/nedlern/a/b.md", "nedlern@ned-box", "/mnt/backup/timeshift/snapshots",
                                 finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY, timeshift_empty)
check("timeshift reports NOT FOUND only after a real search", report.status == NOT_FOUND)

timeshift_no_root = FakeRunner([("ssh", (0, "NOROOT\x00", ""))])
report = finder.search_timeshift("a/b.md", "nedlern@ned-box", "/mnt/backup/timeshift/snapshots",
                                 finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY, timeshift_no_root)
check("an unmounted backup drive on the box is UNAVAILABLE", report.status == UNAVAILABLE)

timeshift_down = FakeRunner([("ssh", (255, "", "ssh: connect to host ned-box port 22: No route to host\n"))])
report = finder.search_timeshift("a/b.md", "nedlern@ned-box", "/mnt/backup/timeshift/snapshots",
                                 finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY, timeshift_down)
check("an unreachable box is UNAVAILABLE and says the snapshots are fine",
      report.status == UNAVAILABLE and any("cannot see them" in l for l in report.lines), str(report.lines))

# --------------------------------------------------------------------------
# the log-store — matched by name, because copies are renamed on the way in
# --------------------------------------------------------------------------


class RunsLocallyRefusesSsh(FakeRunner):
    """Runs every command for real, except ssh, which it records and fails: the store is here."""

    def __call__(self, argv, timeout=None, cwd=None):
        if argv[0] == "ssh":
            self.calls.append(" ".join(argv))
            return 255, "", "ssh: this case must not reach the network"
        self.calls.append(" ".join(argv))
        return finder.run_command(argv, timeout=timeout or finder.SHORT_TIMEOUT_SECONDS, cwd=cwd)


# Imported here rather than with the others: scripts/run-all-test-suites.py
# cites this file's line 793 by number, and a line added above it moves it.
import select  # noqa: E402
import signal  # noqa: E402
import socket  # noqa: E402


def log_store_fixture(tmp):
    """E11 and E14's file as the store held it: two renamed copies, and an older copy at its own path.

    The older copy sits where a cold-read-record keeps its target, under the
    repository path it was read at, as the real store does
    (cold-read-records/2026-09-15-explain-skill-draft/target/docs/drafts/explain-skill-draft.md).
    """
    store = Path(tmp, "nedsnodes-logs")
    shipped = Path(store, "seats", "merge-lane")
    shipped.mkdir(parents=True)
    frozen = Path(store, "cold-read-records", "pr-main-process-design-2026-09-01", "target", "docs", "drafts")
    frozen.mkdir(parents=True)
    files = [
        (Path(frozen, "pr-main-process-design.md"), "2026-09-01 09:00"),
        (Path(shipped, "pr-main-process-design-draft-from-origin-merge-lane-28e4f5f.md"), "2026-09-18 11:00"),
        (Path(shipped, "PR-Main-Process-Design-draft-from-local-merge-lane-33211e6.md"), "2026-09-18 12:00"),
        (Path(shipped, "unrelated-notes.md"), "2026-09-20 12:00"),
    ]
    for path, stamp in files:
        path.write_text("content of %s\n" % path.name)
        when = time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M"))
        os.utime(path, (when, when))
    return store, [path for path, _ in files]


with tempfile.TemporaryDirectory() as tmp:
    store, (exact_copy, older_rename, newer_rename, unrelated) = log_store_fixture(tmp)

    here = RunsLocallyRefusesSsh([])
    report = finder.search_log_store("docs/drafts/pr-main-process-design.md", str(store), "nedlern@ned-box", here)
    listed = [l.strip() for l in report.lines if l.startswith("    ")]
    check("log-store, store here: the copy at the wanted path makes it FOUND, and the renamed copies are listed with it",
          report.status == FOUND and any(str(older_rename) in l for l in listed)
          and any(str(newer_rename) in l for l in listed),
          "%s %s" % (report.status, report.lines))
    check("log-store: the name matches whatever its case, and an unrelated name is not listed",
          any(str(newer_rename) in l for l in listed) and not any(str(unrelated) in l for l in listed),
          str(listed))
    # A FOUND stands alone (walk merge-lane-mac-helper-open-items-and-questions-2026-09-23,
    # item 17): the copy at the wanted path is listed first under its own line,
    # and the renamed copies newer than it follow under theirs, newest first (E13).
    check("log-store: the copy at the wanted path is listed first, then the newer candidates, newest first (E13)",
          [l.split("  ", 1)[1] for l in listed] == [str(exact_copy), str(newer_rename), str(older_rename)],
          str(listed))
    check("log-store: the first line counts the copies at the wanted path alone, and the copy follows it",
          report.lines[0] == "1 file(s) under %s on this machine is at a path ending in "
                             "'docs/drafts/pr-main-process-design.md', newest first:" % store
          and report.lines[1].endswith(str(exact_copy)), str(report.lines[:2]))
    check("log-store: each listed copy carries its time, so the newest can be told at a glance",
          listed and listed[0].startswith("2026-09-01 09:00") and listed[1].startswith("2026-09-18 12:00"),
          str(listed))
    check("log-store: the candidates newer than the copy at the path come under their own line, to be checked (E13)",
          report.lines[2] == "Candidates only, not counted as found: 2 other file(s) with 'pr-main-process-design'"
                             " in their name are newer than the newest copy at 'docs/drafts/pr-main-process-design.md';"
                             " check their content before settling on that copy:",
          str(report.lines))
    check("log-store: no line counts older candidates when there are none",
          not any("older file(s)" in l for l in report.lines), str(report.lines))
    check("log-store, store here: read in place, and nothing is sent over ssh",
          not any(c.startswith("ssh") for c in here.calls), str(here.calls))
    check("log-store, store here: the version copied is the copy at the wanted path, the one the path identifies",
          version_sources(report) == [("file", str(exact_copy))] and report.recovery == [],
          "%s %s" % (version_sources(report), report.recovery))
    finder.copy_found_versions(report)
    check("log-store, store here: this run copies it into the found-copies folder, named for the store and its time",
          len(report.copied) == 1 and os.path.basename(report.copied[0]).startswith("logstore-")
          and report.copied[0].endswith("-pr-main-process-design.md")
          and Path(report.copied[0]).read_bytes() == Path(exact_copy).read_bytes(),
          "%s %s" % (report.copied, report.lines))

    report = finder.search_log_store("docs/drafts/PR-Main-Process-Design.md", str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: the wanted path is matched whatever its case",
          report.status == FOUND and version_sources(report) == [("file", str(exact_copy))],
          "%s %s" % (report.status, version_sources(report)))

    report = finder.search_log_store("docs/drafts/nowhere-at-all.md", str(store), "nedlern@ned-box",
                                     RunsLocallyRefusesSsh([]))
    check("log-store: a name in no file is NOT FOUND after a real search",
          report.status == NOT_FOUND and any("searched every file name under" in l for l in report.lines),
          "%s %s" % (report.status, report.lines))

    over_ssh = LocalShellRunner([], Path(tmp))
    report = finder.search_log_store("pr-main-process-design.md", str(store), "nedlern@ned-box", over_ssh,
                                     store_is_here=False)
    ssh_calls = [c for c in over_ssh.calls if c.startswith("ssh")]
    check("log-store, store on the box: one ssh call, BatchMode and a short connect timeout",
          len(ssh_calls) == 1 and "BatchMode=yes" in ssh_calls[0]
          and "ConnectTimeout=%d" % finder.BOX_LOG_STORE_CONNECT_TIMEOUT_SECONDS in ssh_calls[0],
          str(over_ssh.calls))
    check("log-store, store on the box: the same walk runs there and FINDS the same three copies",
          report.status == FOUND and sum(1 for l in report.lines if l.startswith("    2026-")) == 3,
          "%s %s" % (report.status, report.lines))
    check("log-store, store on the box: the version is read from the box",
          [(version.kind, version.host, version.source) for version in report.versions]
          == [("box-file", "nedlern@ned-box", str(exact_copy))] and report.recovery == [],
          "%s %s" % (version_sources(report), report.recovery))
    fetched = []

    def fetch_from_box(argv):
        fetched.append(argv)
        return 0, b"the box's copy\n", ""
    finder.copy_found_versions(report, fetch=fetch_from_box)
    check("log-store, store on the box: ... over one ssh with BatchMode and a short connect timeout, as cat of the "
          "quoted path, and copied into the folder",
          len(fetched) == 1 and fetched[0][:5] == ["ssh", "-o", "BatchMode=yes", "-o",
                                                  "ConnectTimeout=%d" % finder.BOX_LOG_STORE_CONNECT_TIMEOUT_SECONDS]
          and fetched[0][5] == "nedlern@ned-box" and fetched[0][6] == "cat -- %s" % shlex.quote(str(exact_copy))
          and len(report.copied) == 1 and Path(report.copied[0]).read_bytes() == b"the box's copy\n",
          "%s %s %s" % (fetched, report.copied, report.lines))
    report = finder.search_log_store("pr-main-process-design.md", str(store), "nedlern@ned-box",
                                     LocalShellRunner([], Path(tmp)), store_is_here=False)

    def box_refuses(argv):
        return 255, b"", "ssh: connect to host ned-box port 22: Connection refused\n"
    finder.copy_found_versions(report, fetch=box_refuses)
    check("log-store, store on the box: a copy that fails is reported with ssh's own words, and nothing is written",
          report.copied == [] and len(report.copy_failures) == 1
          and any(l.startswith("could NOT copy nedlern@ned-box:%s — ssh exited 255: ssh: connect to host" % exact_copy)
                  for l in report.lines),
          "%s %s" % (report.copied, report.lines))
    check("log-store, store on the box: ... and a hit none of whose versions could be copied exits 4, not 0",
          finder.exit_status([report]) == finder.EXIT_FOUND_BUT_NOT_COPIED
          and "Could NOT copy every version log-store found" in finder.render_summary([report]),
          "%s\n%s" % (finder.exit_status([report]), finder.render_summary([report])))

    report = finder.search_log_store("pr-main-process-design.md", str(Path(tmp, "no-store-here")),
                                     "nedlern@ned-box", LocalShellRunner([], Path(tmp)), store_is_here=False)
    check("log-store: a root the box does not have is UNAVAILABLE, naming it",
          report.status == UNAVAILABLE and any("does not exist on ned-box (" in l for l in report.lines),
          "%s %s" % (report.status, report.lines))

    for index in range(finder.LOG_STORE_HITS_SHOWN + 2):
        Path(store, "seats", "merge-lane", "pr-main-process-design-extra-%02d.md" % index).write_text("x\n")
    report = finder.search_log_store("pr-main-process-design.md", str(store), "", RunsLocallyRefusesSsh([]))
    # Fourteen candidates newer than the copy at the path: the case PR 702's
    # review 5298941029 reproduced, where one listing cut at ten across every
    # name left the found copy out of its own FOUND.
    check("log-store: with more newer candidates than a listing holds, the copy at the path is still listed, first",
          report.status == FOUND and report.lines[1].endswith(str(exact_copy)), str(report.lines[:3]))
    check("log-store: more candidates than the report lists end in a count of the rest",
          sum(1 for l in report.lines if l.startswith("    2026-")) == 1 + finder.LOG_STORE_HITS_SHOWN
          and any("... and 4 more" in l for l in report.lines),
          str(report.lines))
    # Codex P2 on review 5298743638: the rest were a bare count, with nothing
    # saying how to see them. The line now carries the command, and the
    # command is run here: it must list every match, not only the ten shown.
    more = [l for l in report.lines if "... and 4 more" in l]
    command = more[0].split("list them all with: ", 1)[1] if more and "list them all with: " in more[0] else ""
    listed_by_command = subprocess.run(["sh", "-c", command], capture_output=True, text=True)
    check("log-store: the count of the rest names a command, and that command lists every match",
          command.startswith("find ") and listed_by_command.returncode == 0
          and len(listed_by_command.stdout.splitlines()) == finder.LOG_STORE_HITS_SHOWN + 5,
          "%r -> exit %s\n%s" % (command, listed_by_command.returncode, listed_by_command.stdout))
    report = finder.search_log_store("pr-main-process-design.md", str(store), "nedlern@ned-box",
                                     LocalShellRunner([], Path(tmp)), store_is_here=False)
    more = [l for l in report.lines if "... and 4 more" in l]
    check("log-store, store on the box: the list-them-all command is the same find, sent over ssh",
          more and more[0].split("list them all with: ", 1)[-1].startswith("ssh nedlern@ned-box 'find "),
          str(more))

    if os.geteuid() != 0:
        locked = Path(tmp, "locked-store")
        Path(locked, "sealed").mkdir(parents=True)
        os.chmod(str(Path(locked, "sealed")), 0)
        try:
            report = finder.search_log_store("pr-main-process-design.md", str(locked), "",
                                             RunsLocallyRefusesSsh([]))
        finally:
            os.chmod(str(Path(locked, "sealed")), 0o700)
        check("log-store: a directory the walk cannot read makes an empty search UNAVAILABLE, naming it",
              report.status == UNAVAILABLE and any("could not read 1 directory" in l and "sealed" in l
                                                   for l in report.lines),
              "%s %s" % (report.status, report.lines))

log_store_box_down = FakeRunner([("ssh", (255, "", "ssh: connect to host ned-box port 22: Operation timed out\n"))])
report = finder.search_log_store("a/b.md", NO_LOG_STORE_ON_THIS_MACHINE, "nedlern@ned-box", log_store_box_down)
check("log-store: an unreachable box is UNAVAILABLE with ssh's words and how to see why, never NOT FOUND",
      report.status == UNAVAILABLE and any("unreachable" in l and "timed out" in l for l in report.lines)
      and any("ssh nedlern@ned-box true" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

log_store_timed_out = FakeRunner([("ssh", (124, "", "timed out after 20s: ssh ..."))])
report = finder.search_log_store("a/b.md", NO_LOG_STORE_ON_THIS_MACHINE, "nedlern@ned-box", log_store_timed_out)
check("log-store: a search that does not complete is UNAVAILABLE, not a searched store",
      report.status == UNAVAILABLE and any("did not complete (exit 124)" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

report = finder.search_log_store("a/b.md", NO_LOG_STORE_ON_THIS_MACHINE, "", FakeRunner([]))
check("log-store: not here and no ssh host is UNAVAILABLE, saying why it was not searched",
      report.status == UNAVAILABLE and any(l.startswith("not searched") for l in report.lines),
      "%s %s" % (report.status, report.lines))

check("log-store: the name matched is the file's stem, lower-cased",
      finder._name_to_match_in_the_log_store("docs/drafts/PR-Main-Process-Design.md") == "pr-main-process-design"
      and finder._name_to_match_in_the_log_store("./.env") == ".env")

# Only the exact name is FOUND. mac-claude's review 5298558956 on PR 702, reproduced
# against the real store: nowhere/never-existed/plan.md matched 88 names containing
# "plan", came back FOUND with exit 0, "Recoverable from: log-store." and a cp of an
# unrelated file.
with tempfile.TemporaryDirectory() as tmp:
    store, (exact_copy, older_rename, newer_rename, unrelated) = log_store_fixture(tmp)
    exact_copy.unlink()
    report = finder.search_log_store("docs/drafts/pr-main-process-design.md", str(store), "", RunsLocallyRefusesSsh([]))
    listed = [l.strip() for l in report.lines if l.startswith("    ")]
    check("log-store: renamed copies alone are NOT FOUND, with no recovery command",
          report.status == NOT_FOUND and report.recovery == [], "%s %s %s" % (report.status, report.lines, report.recovery))
    check("log-store: ... but they are still listed newest first, as candidates (E11, E14)",
          [l.split("  ", 1)[1] for l in listed] == [str(newer_rename), str(older_rename)]
          and any("candidates only, not counted as found" in l for l in report.lines)
          and getattr(report, "candidate_copies", 0) == 2,
          str(report.lines))
    check("log-store: ... and it says no file is at the wanted path",
          any("none is at a path ending in 'docs/drafts/pr-main-process-design.md'" in l for l in report.lines),
          str(report.lines))
    check("log-store: a candidates-only report counts as not found in the summary and the exit code",
          finder.exit_status([report]) == 1
          and "Recoverable from" not in finder.render_summary([report])
          and "Candidates only, not counted as found: log-store" in finder.render_summary([report]),
          finder.render_summary([report]))

    walk = Path(store, "walk")
    walk.mkdir()
    Path(walk, "rulings-agents-cannot-find-from-problem-to-build-plan-minutes.md").write_text("minutes\n")
    Path(walk, "plan-of-something-else.md").write_text("other\n")
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        code = finder.main(["nowhere/never-existed/plan.md", "--repo", str(tmp), "--log-store-root", str(store),
                            "--skip", "localsnapshots", "--skip", "git", "--skip", "reflog", "--skip", "transcripts",
                            "--skip", "box", "--skip", "timemachine"],
                           runner=RunsLocallyRefusesSsh([]))
    text = captured.getvalue()
    check("a path that never existed, whose stem is in other names, exits 1: not found, not recoverable",
          code == 1 and "Recoverable from" not in text and "$ cp" not in text
          and "No surface that could be searched has it." in text
          and "Candidates only, not counted as found: log-store" in text,
          "exit=%s\n%s" % (code, text))

    if os.geteuid() != 0:
        Path(store, "sealed").mkdir()
        os.chmod(str(Path(store, "sealed")), 0)
        try:
            report = finder.search_log_store("pr-main-process-design.md", str(store), "", RunsLocallyRefusesSsh([]))
        finally:
            os.chmod(str(Path(store, "sealed")), 0o700)
        check("log-store: candidates with an unread directory are UNAVAILABLE, since the exact name could be there",
              report.status == UNAVAILABLE and getattr(report, "candidate_copies", 0) == 2
              and any("could not read 1 directory" in l for l in report.lines),
              "%s %s" % (report.status, report.lines))

# Only a copy AT THE WANTED PATH is FOUND. mac-claude's review 5298738764 on PR 702
# (Codex P1): the store reuses file names across records, 40 dispositions.md and
# 11 SKILL.md on 2026-09-24, and matching the name alone made this tool's founding
# path come back FOUND, exit 0, with a cp of another record's dispositions.md.
FOUNDING_PATH = "md-review-records/2026-08-11-ghi-info-agent-design/dispositions.md"
with tempfile.TemporaryDirectory() as tmp:
    store = Path(tmp, "nedsnodes-logs")
    other_record = Path(store, "cold-read-records", "2026-09-05-SKILL", "dispositions.md")
    other_record.parent.mkdir(parents=True)
    other_record.write_text("another record's dispositions\n")
    report = finder.search_log_store(FOUNDING_PATH, str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: the same file name in another directory is NOT FOUND, with no recovery command",
          report.status == NOT_FOUND and report.recovery == [] and getattr(report, "candidate_copies", 0) == 1,
          "%s %s %s" % (report.status, report.lines, report.recovery))
    check("log-store: ... it is listed as a candidate, saying it has the name but another directory",
          any(str(other_record) in l for l in report.lines)
          and any("1 of them is named 'dispositions.md' but in another directory" in l for l in report.lines),
          str(report.lines))
    check("log-store: ... and the run counts it as not found: exit 1, nothing recoverable",
          finder.exit_status([report]) == 1 and "Recoverable from" not in finder.render_summary([report]),
          finder.render_summary([report]))

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        code = finder.main(["nowhere/never-existed/dispositions.md", "--repo", str(tmp), "--log-store-root", str(store),
                            "--skip", "localsnapshots", "--skip", "git", "--skip", "reflog", "--skip", "transcripts",
                            "--skip", "box", "--skip", "timemachine"],
                           runner=RunsLocallyRefusesSsh([]))
    text = captured.getvalue()
    check("a path that never existed, whose file name another record uses, exits 1 with no cp",
          code == 1 and "Recoverable from" not in text and "$ cp" not in text
          and "Candidates only, not counted as found: log-store" in text,
          "exit=%s\n%s" % (code, text))

    report = finder.search_log_store("dispositions.md", str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: a bare file name still matches that name in any directory, as it does in git",
          report.status == FOUND and version_sources(report) == [("file", str(other_record))],
          "%s %s" % (report.status, version_sources(report)))
    report = finder.search_log_store(str(other_record), str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: a store file asked for by its own absolute path is FOUND",
          report.status == FOUND and version_sources(report) == [("file", str(other_record))],
          "%s %s" % (report.status, version_sources(report)))

    at_its_path = Path(store, "cold-read-records", "2026-08-11-ghi-info-agent-design", "target",
                       *FOUNDING_PATH.split("/"))
    at_its_path.parent.mkdir(parents=True)
    at_its_path.write_text("the founding dispositions\n")
    older = time.mktime(time.strptime("2026-08-12 09:00", "%Y-%m-%d %H:%M"))
    os.utime(str(at_its_path), (older, older))
    report = finder.search_log_store(FOUNDING_PATH, str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: a copy kept under a record's target/ at the wanted path is FOUND, and is what is copied",
          report.status == FOUND and version_sources(report) == [("file", str(at_its_path))],
          "%s %s %s" % (report.status, report.lines, report.recovery))
    check("log-store: ... and the newer same-name file elsewhere is flagged as a candidate to check, not copied",
          any("1 other file(s) with 'dispositions' in their name are newer than the newest copy at %r" % FOUNDING_PATH
              in l for l in report.lines)
          and report.lines[1].endswith(str(at_its_path)), str(report.lines))

    skill_target = Path(store, "cold-read-records", "SKILL-ghi-write-2026-09-19", "target",
                        ".claude", "skills", "ghi-write", "SKILL.md")
    skill_target.parent.mkdir(parents=True)
    skill_target.write_text("the ghi-write skill\n")
    report = finder.search_log_store(".claude/skills/ghi-write/SKILL.md", str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: a skill kept at its own path under target/ is FOUND, whatever the case of its name",
          report.status == FOUND and version_sources(report) == [("file", str(skill_target))],
          "%s %s %s" % (report.status, report.lines, report.recovery))
    report = finder.search_log_store(".claude/skills/never-existed-skill/SKILL.md", str(store), "",
                                     RunsLocallyRefusesSsh([]))
    check("log-store: ... while another skill's SKILL.md is only a candidate for a skill that never existed",
          report.status == NOT_FOUND and report.recovery == [] and getattr(report, "candidate_copies", 0) == 1,
          "%s %s %s" % (report.status, report.lines, report.recovery))
    check("log-store: ... and the report names the path as the caller wrote it, not lower-cased",
          any("none is at a path ending in '.claude/skills/never-existed-skill/SKILL.md'" in l for l in report.lines)
          and any("is named 'SKILL.md' but in another directory" in l for l in report.lines),
          str(report.lines))

    split_component = Path(store, "seats", "merge-lane", "mydrafts", "plan.md")
    split_component.parent.mkdir(parents=True)
    split_component.write_text("x\n")
    report = finder.search_log_store("drafts/plan.md", str(store), "", RunsLocallyRefusesSsh([]))
    check("log-store: the path must end at a directory boundary: mydrafts/plan.md is not drafts/plan.md",
          report.status == NOT_FOUND and getattr(report, "candidate_copies", 0) == 1,
          "%s %s" % (report.status, report.lines))

    bracketed = Path(store, "seats", "merge-lane", "notes[1].md")
    bracketed.write_text("x\n")
    Path(store, "seats", "merge-lane", "notes1.md").write_text("x\n")
    command = finder._command_listing_every_log_store_name(str(store), "notes[1]", True, "")
    listed_by_command = subprocess.run(["sh", "-c", command], capture_output=True, text=True)
    check("log-store: the list-them-all command matches a name's brackets literally, as the walk does",
          listed_by_command.returncode == 0 and len(listed_by_command.stdout.splitlines()) == 1
          and "notes[1].md" in listed_by_command.stdout,
          "%r -> exit %s\n%s" % (command, listed_by_command.returncode, listed_by_command.stdout))

with tempfile.TemporaryDirectory() as tmp:
    store, _ = log_store_fixture(tmp)
    here_skip_box = RunsLocallyRefusesSsh([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
    reports = finder.build_report("docs/drafts/pr-main-process-design.md", "/not-a-repo", "/nonexistent-transcripts",
                                  "nedlern@ned-box", "/mnt/backup/timeshift/snapshots",
                                  finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY, skip={"localsnapshots", "box", "timemachine"},
                                  runner=here_skip_box, log_store_root=str(store))
    check("--skip box on the machine that holds the store still reads it in place, sending nothing over ssh",
          [r.status for r in reports if r.surface == "log-store"] == [FOUND]
          and not any(c.startswith("ssh") for c in here_skip_box.calls),
          "%s %s" % ([(r.surface, r.status) for r in reports], here_skip_box.calls))

skip_log_store = FakeRunner([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git")), ("ssh", (1, "", ""))])
reports = finder.build_report("a/b.md", "/not-a-repo", "/nonexistent-transcripts", "nedlern@ned-box",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"localsnapshots", "logstore", "reflog", "timemachine"}, runner=skip_log_store,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
check("--skip logstore and --skip reflog drop those two surfaces and nothing else",
      [r.surface for r in reports] == ["git", "transcripts", "timeshift"]
      and not any("PROBEFAIL" in c for c in skip_log_store.calls),
      "%s %s" % ([r.surface for r in reports], skip_log_store.calls))

order_everything = FakeRunner([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git")), ("ssh", (1, "", ""))])
reports = finder.build_report("a/b.md", "/not-a-repo", "/nonexistent-transcripts", "nedlern@ned-box",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"localsnapshots", "timemachine"}, runner=order_everything,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
check("the surfaces run in the docstring's order: the two fast new ones before transcripts and Timeshift",
      [r.surface for r in reports] == ["git", "git reflog", "log-store", "transcripts", "timeshift"],
      str([r.surface for r in reports]))

# --------------------------------------------------------------------------
# the box's own surfaces, searched on the box itself
# --------------------------------------------------------------------------

# GHI "The backup search cannot search ned-box's Timeshift when it runs on
# ned-box, because it reaches "the box" by ssh to itself": from the box, the
# ssh to nedlern@ned-box fails before logging in, so Timeshift was never
# searched there and every run ended "Could NOT search: transcripts, timeshift".


class RunsBashAndGrepHere(FakeRunner):
    """Runs bash and grep for real, in `cwd`, and records every command.

    Those are the two a run on the box starts for its own transcripts and
    Timeshift; anything else, ssh included, answers from the table, so an
    ssh that should not have been sent is recorded rather than attempted.
    """

    def __init__(self, table, cwd):
        FakeRunner.__init__(self, table)
        self.cwd = str(cwd)

    def __call__(self, argv, timeout=None, cwd=None):
        if argv[0] not in ("bash", "grep"):
            return FakeRunner.__call__(self, argv, timeout, cwd)
        self.calls.append(" ".join(argv))
        return finder.run_command(argv, timeout=timeout or finder.SHORT_TIMEOUT_SECONDS, cwd=self.cwd)


def run_as_if_on(machine_is_ned_box, wanted, box, runner, snapshot_root=None,
                 skip=("localsnapshots", "git", "reflog", "logstore", "timemachine"),
                 log_store_root=NO_LOG_STORE_ON_THIS_MACHINE):
    """build_report as main() calls it, with this machine's name answered as given."""
    finder.running_on_ned_box = lambda: machine_is_ned_box
    try:
        return finder.build_report(wanted, "/not-a-repo", str(Path(box, ".claude", "projects")), "nedlern@ned-box",
                                   snapshot_root or str(Path(box, "snapshots")), str(Path(box, "lists")),
                                   skip=set(skip),
                                   runner=runner, log_store_root=log_store_root)
    finally:
        finder.running_on_ned_box = lambda: False


with tempfile.TemporaryDirectory() as tmp:
    box = Path(tmp, "box")
    kept = Path(box, "snapshots", "2026-08-14_11-35-50", "localhost", "seat-a", "a")
    kept.mkdir(parents=True)
    Path(kept, "b.md").write_text("content Timeshift kept\n")
    Path(box, "snapshots", "2026-08-13_10-00-00", "localhost", "seat-a").mkdir(parents=True)
    for snap in ("2026-08-13_10-00-00", "2026-08-14_11-35-50"):
        Path(box, "snapshots", snap, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER).write_text("{}\n")
    Path(box, "lists").mkdir()
    list_writer.write_list(str(Path(box, "snapshots")), "2026-08-14_11-35-50", str(Path(box, "lists")), ("/seat-a",))
    projects = Path(box, ".claude", "projects", "p")
    projects.mkdir(parents=True)
    Path(projects, "quiet.jsonl").write_text('{"text": "nothing relevant"}\n')
    Path(projects, "session.jsonl").write_text('{"text": "read a/b.md today"}\n')

    on_box = RunsBashAndGrepHere([], box)
    reports = run_as_if_on(True, "nowhere/c.md", box, on_box)
    by_surface = {r.surface: r for r in reports}
    check("on the box: no command is sent over ssh",
          not any(c.startswith("ssh") for c in on_box.calls), str(on_box.calls))
    check("on the box: the Timeshift probe runs in place, through bash",
          any(c.startswith("bash -c ") and "ROOT=" in c for c in on_box.calls), str(on_box.calls))
    check("on the box: the transcripts grep runs in place, over the box's own directory",
          any(c.startswith("grep -rl") and c.endswith(str(Path(box, ".claude", "projects"))) for c in on_box.calls),
          str(on_box.calls))
    check("on the box: Timeshift is searched, and NOT FOUND after a real search on ned-box",
          by_surface["timeshift"].status == NOT_FOUND
          and by_surface["timeshift"].lines == ["searched only snapshot 2026-08-14_11-35-50 on ned-box, from its "
                                                "file-name list; a full path, starting with /, searches every snapshot"],
          "%s %s" % (by_surface["timeshift"].status, by_surface["timeshift"].lines))
    check("on the box, with no log-store copy of the Mac's transcripts: transcripts names ned-box, says the Mac "
          "was not searched and why, and names the copy it looked for",
          by_surface["transcripts"].lines
          == ["ned-box: searched %s, no transcript mentions it" % Path(box, ".claude", "projects"),
              "the Mac: not searched — a run on ned-box cannot search the Mac; run the locator on the Mac, which searches both machines",
              "the Mac's log-store copy, %s, does not exist, so it was not searched either"
              % Path(NO_LOG_STORE_ON_THIS_MACHINE, "agent-session-files-by-machine", "mac", "projects")],
          str(by_surface["transcripts"].lines))
    summary = finder.render_summary(reports)
    check("on the box: nothing found still exits 3, and the summary names transcripts alone, for the Mac",
          by_surface["transcripts"].status == UNAVAILABLE and finder.exit_status(reports) == finder.EXIT_INCOMPLETE
          and "Could NOT search: transcripts —" in summary,
          "%s exit %s\n%s" % (by_surface["transcripts"].status, finder.exit_status(reports), summary))

    on_box = RunsBashAndGrepHere([], box)
    reports = run_as_if_on(True, "a/b.md", box, on_box)
    by_surface = {r.surface: r for r in reports}
    kept_copy = str(Path(kept, "b.md"))
    check("on the box: a file Timeshift kept is FOUND in place, and copied by this run straight from the snapshot",
          by_surface["timeshift"].status == FOUND and by_surface["timeshift"].recovery == []
          and version_sources(by_surface["timeshift"]) == [("file", kept_copy)]
          and len(by_surface["timeshift"].copied) == 1
          and os.path.basename(by_surface["timeshift"].copied[0]).startswith("timeshift-")
          and Path(by_surface["timeshift"].copied[0]).read_bytes() == Path(kept_copy).read_bytes()
          and by_surface["timeshift"].lines[0] == "1 snapshot path(s) on ned-box have it, newest first:",
          "%s %s %s" % (by_surface["timeshift"].status, by_surface["timeshift"].lines, by_surface["timeshift"].recovery))
    check("on the box: a transcript of the box's that mentions it is FOUND, named as ned-box's",
          by_surface["transcripts"].status == FOUND
          and "ned-box: 1 session transcript(s) mention it" in by_surface["transcripts"].lines,
          str(by_surface["transcripts"].lines))
    check("on the box: ... and still nothing over ssh", not any(c.startswith("ssh") for c in on_box.calls),
          str(on_box.calls))

    only_timeshift = ("localsnapshots", "git", "reflog", "logstore", "transcripts", "timemachine")
    reports = run_as_if_on(True, "nowhere/c.md", box, RunsBashAndGrepHere([], box),
                           snapshot_root=str(Path(box, "no-drive")), skip=only_timeshift)
    check("on the box: an unmounted backup drive is UNAVAILABLE and names ned-box",
          [(r.status, r.lines) for r in reports]
          == [(UNAVAILABLE, ["%s does not exist on ned-box — is the backup drive mounted?" % Path(box, "no-drive")])],
          str([(r.status, r.lines) for r in reports]))

    on_mac = FakeRunner([("ssh", (1, "", ""))])
    reports = run_as_if_on(False, "nowhere/c.md", box, on_mac)
    by_surface = {r.surface: r for r in reports}
    check("on the Mac: transcripts and Timeshift still reach the box over ssh, one call each",
          sum(1 for c in on_mac.calls if c.startswith("ssh") and "nedlern@ned-box" in c and ".claude/projects" in c) == 1
          and sum(1 for c in on_mac.calls if c.startswith("ssh") and "nedlern@ned-box" in c and "ROOT=" in c) == 1
          and not any(c.startswith("bash") for c in on_mac.calls),
          str(on_mac.calls))
    check("on the Mac: transcripts' local half is still this Mac's",
          by_surface["transcripts"].lines[0].startswith("this Mac: ")
          and any(l.startswith("ned-box (nedlern@ned-box)") for l in by_surface["transcripts"].lines),
          str(by_surface["transcripts"].lines))

    # A local bash exits 255 only on its own account: it is not ssh's
    # "could not connect", so on the box it is a search that did not complete.
    reports = run_as_if_on(True, "a/b.md", box, FakeRunner([("bash", (255, "", "bash: oops\n"))]),
                           skip=only_timeshift)
    check("on the box: a probe exiting 255 did not complete; it is never 'the box is unreachable'",
          [(r.status, r.lines) for r in reports]
          == [(UNAVAILABLE, ["the search on ned-box did not complete (exit 255) — bash: oops"])],
          str([(r.status, r.lines) for r in reports]))

# THE MAC'S HALF OF TRANSCRIPTS, ON THE BOX: the log-store's copy of the Mac's
# transcripts is grepped in place. A copy grepped in full counts as searched;
# one that is missing, holds no transcript, or makes grep fail does not.
import shlex  # noqa: E402

ONLY_TRANSCRIPTS = ("localsnapshots", "git", "reflog", "logstore", "timeshift", "timemachine")


class CopyGrepFails(RunsBashAndGrepHere):
    """grep over the one directory named fails as an unreadable tree does; everything else runs for real."""

    def __init__(self, cwd, failing_dir):
        RunsBashAndGrepHere.__init__(self, [], cwd)
        self.failing_dir = str(failing_dir)

    def __call__(self, argv, timeout=None, cwd=None):
        if argv[0] == "grep" and argv[-1] == self.failing_dir:
            self.calls.append(" ".join(argv))
            return 2, "", "grep: %s/p: Permission denied\n" % self.failing_dir
        return RunsBashAndGrepHere.__call__(self, argv, timeout, cwd)


with tempfile.TemporaryDirectory() as tmp:
    box = Path(tmp, "box")
    box_projects = Path(box, ".claude", "projects", "p")
    box_projects.mkdir(parents=True)
    Path(box_projects, "quiet.jsonl").write_text('{"text": "nothing relevant"}\n')
    store = Path(tmp, "store")
    copy = Path(store, "agent-session-files-by-machine", "mac", "projects")
    mac_session = Path(copy, "-Users-el-agents-x", "mac-session.jsonl")
    mac_session.parent.mkdir(parents=True)
    mac_session.write_text('{"text": "wrote mac/only.md here"}\n')
    written = time.time() - 600
    os.utime(mac_session, (written, written))

    on_box = RunsBashAndGrepHere([], box)
    reports = run_as_if_on(True, "mac/only.md", box, on_box, skip=ONLY_TRANSCRIPTS, log_store_root=str(store))
    transcripts = reports[0]
    check("on the box: a Mac transcript in the log-store copy is FOUND, named as the Mac's copy",
          transcripts.status == FOUND
          and "the Mac, from its log-store copy: 1 session transcript(s) mention it" in transcripts.lines
          and ("    " + str(mac_session)) in transcripts.lines,
          "%s %s" % (transcripts.status, transcripts.lines))
    check("on the box: ... its recovery command reads the copy in place",
          transcripts.recovery == ["N=mac/only.md perl -ne %s %s | head"
                                   % (shlex.quote(finder.TRANSCRIPT_CONTEXT_PERL_PROGRAM),
                                      shlex.quote(str(mac_session)))],
          str(transcripts.recovery))
    check("on the box: ... the copy is grepped in place, and nothing goes over ssh",
          any(c.startswith("grep -rl") and c.endswith(str(copy)) for c in on_box.calls)
          and not any(c.startswith("ssh") for c in on_box.calls),
          str(on_box.calls))

    on_box = RunsBashAndGrepHere([], box)
    reports = run_as_if_on(True, "nowhere/c.md", box, on_box, skip=ONLY_TRANSCRIPTS, log_store_root=str(store))
    transcripts = reports[0]
    age_line = ("the copy's newest transcript was last written on the Mac at %s UTC, 10 min before this search; "
                "a Mac transcript written after the copy's last mirror pass is not in it"
                % time.strftime("%Y-%m-%d %H:%M", time.gmtime(written)))
    stamp = Path(store, "agent-session-files-by-machine", "mac", "last-complete-mirror-pass-utc.txt")
    no_stamp_line = ("the Mac's mirror has left no pass-time stamp at %s, so when the Mac's mirror last completed "
                     "a pass is not known on ned-box" % stamp)
    check("on the box: a copy grepped in full and empty is NOT FOUND, with the copy's measured age",
          transcripts.status == NOT_FOUND
          and transcripts.lines == ["ned-box: searched %s, no transcript mentions it" % Path(box, ".claude", "projects"),
                                    "the Mac, from its log-store copy: searched %s, no transcript mentions it" % copy,
                                    age_line, no_stamp_line],
          "%s %s" % (transcripts.status, transcripts.lines))

    passed = time.time() - 3 * 60
    stamp.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(passed)) + "\n")
    reports = run_as_if_on(True, "nowhere/c.md", box, RunsBashAndGrepHere([], box), skip=ONLY_TRANSCRIPTS,
                           log_store_root=str(store))
    check("on the box: the mirror's pass-time stamp is read and its time and age printed after the copy's age, "
          "the status unchanged",
          reports[0].status == NOT_FOUND
          and reports[0].lines[-2:] == [
              age_line,
              "the Mac's mirror last completed a pass that started at %s UTC, 3 min before this search, by its stamp at %s"
              % (time.strftime("%Y-%m-%d %H:%M", time.gmtime(passed)), stamp)],
          "%s %s" % (reports[0].status, reports[0].lines))

    reports = run_as_if_on(True, "mac/only.md", box, RunsBashAndGrepHere([], box), skip=ONLY_TRANSCRIPTS,
                           log_store_root=str(store))
    check("on the box: ... and after a hit as well, FOUND unchanged",
          reports[0].status == FOUND
          and any(line.startswith("the Mac's mirror last completed a pass that started at ") for line in reports[0].lines),
          "%s %s" % (reports[0].status, reports[0].lines))

    stamp.write_text("half a ti")
    reports = run_as_if_on(True, "nowhere/c.md", box, RunsBashAndGrepHere([], box), skip=ONLY_TRANSCRIPTS,
                           log_store_root=str(store))
    check("on the box: a stamp that holds no time says so, quoting it, and the pass time is not known",
          reports[0].status == NOT_FOUND
          and reports[0].lines[-1] == ("the Mac's mirror pass-time stamp at %s holds no time ('half a ti'), so when "
                                       "the Mac's mirror last completed a pass is not known on ned-box" % stamp),
          "%s %s" % (reports[0].status, reports[0].lines))
    stamp.unlink()
    check("on the box: ... so transcripts leaves 'Could NOT search', and a run of that surface alone exits 1",
          finder.exit_status(reports) == finder.EXIT_NOT_FOUND_EVERYWHERE
          and "Could NOT search" not in finder.render_summary(reports),
          "exit %s\n%s" % (finder.exit_status(reports), finder.render_summary(reports)))

    empty_store = Path(tmp, "empty-store")
    empty_copy = Path(empty_store, "agent-session-files-by-machine", "mac", "projects")
    Path(empty_copy, "p").mkdir(parents=True)
    Path(empty_copy, "p", "notes.txt").write_text("a mention outside any transcript: nowhere/c.md\n")
    reports = run_as_if_on(True, "nowhere/c.md", box, RunsBashAndGrepHere([], box), skip=ONLY_TRANSCRIPTS,
                           log_store_root=str(empty_store))
    check("on the box: a copy holding no session transcript is UNAVAILABLE, keeping the not-searched line",
          reports[0].status == UNAVAILABLE
          and reports[0].lines[1:] == ["the Mac: not searched — a run on ned-box cannot search the Mac; run the locator on the Mac, which searches both machines",
                                       "the Mac's log-store copy, %s, holds no session transcript, so it was not "
                                       "searched either" % empty_copy],
          "%s %s" % (reports[0].status, reports[0].lines))

    reports = run_as_if_on(True, "nowhere/c.md", box, CopyGrepFails(box, copy), skip=ONLY_TRANSCRIPTS,
                           log_store_root=str(store))
    check("on the box: a copy grep that fails is UNAVAILABLE, keeps the not-searched line, and quotes grep",
          reports[0].status == UNAVAILABLE
          and reports[0].lines[1:] == ["the Mac: not searched — a run on ned-box cannot search the Mac; run the locator on the Mac, which searches both machines",
                                       "the Mac's log-store copy, %s: grep failed (exit 2) — grep: %s/p: "
                                       "Permission denied" % (copy, copy)],
          "%s %s" % (reports[0].status, reports[0].lines))

    on_mac = FakeRunner([("ssh", (1, "", ""))])
    reports = run_as_if_on(False, "mac/only.md", box, on_mac, skip=ONLY_TRANSCRIPTS, log_store_root=str(store))
    check("on the Mac: the log-store copy is never read, even where its path exists; the two halves are "
          "this Mac's own and the box's over ssh",
          not any(str(copy) in c for c in on_mac.calls)
          and not any("log-store copy" in l for l in reports[0].lines)
          and reports[0].lines[0].startswith("this Mac: ")
          and any(l.startswith("ned-box (nedlern@ned-box)") for l in reports[0].lines),
          "%s %s" % (on_mac.calls, reports[0].lines))

age_words = getattr(finder, "_age_in_words", lambda seconds: None)
check("the copy's age reads in minutes under two hours, in hours under two days, and in days after",
      [age_words(s) for s in (-5, 59, 60, 7199, 7200, 172799, 172800)]
      == ["0 min", "0 min", "1 min", "119 min", "2 h", "47 h", "2 days"],
      str([age_words(s) for s in (-5, 59, 60, 7199, 7200, 172799, 172800)]))

mirror_spec = importlib.util.spec_from_file_location(
    "transcript_mirror_to_log_store", MODULE_PATH.with_name("transcript-mirror-to-log-store.py"))
mirror = importlib.util.module_from_spec(mirror_spec)
mirror_spec.loader.exec_module(mirror)
copy_parts = getattr(finder, "MAC_TRANSCRIPTS_COPY_UNDER_LOG_STORE", None)
_, mirror_transcripts_root = mirror.split_destination(mirror.LOG_STORE_AGENT_SESSION_FILES_DESTINATION)
check("the Mac's copy is where the mirror writes it: <log-store>/agent-session-files-by-machine/<the Mac's name>/<projects' name>",
      copy_parts is not None
      and os.path.join(finder.DEFAULT_LOG_STORE_ROOT, *copy_parts)
      == str(mirror_transcripts_root / mirror.MACHINE_NAME_ELSEWHERE / "projects")
      == "/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/mac/projects"
      and ("projects", Path(".claude", "projects"), "projects") in [(name, Path(path), store)
                                                                   for name, path, store, _ in mirror.SOURCES]
      and Path(finder.DEFAULT_TRANSCRIPTS_DIR) == Path("~", ".claude", "projects"),
      "%s %s %s" % (copy_parts, mirror_transcripts_root, mirror.SOURCES))

check("the stamp the backup search reads is the one the mirror writes, beside the Mac copy's projects/, in the "
      "format the mirror writes",
      getattr(finder, "MAC_MIRROR_PASS_STAMP_FILE_NAME", None) == getattr(mirror, "MIRROR_PASS_STAMP_FILE_NAME", ())
      and getattr(finder, "MAC_MIRROR_PASS_STAMP_FORMAT", None) == "%Y-%m-%dT%H:%M:%SZ"
      and '"%Y-%m-%dT%H:%M:%SZ"' in MODULE_PATH.with_name("transcript-mirror-to-log-store.py").read_text(),
      "%s %s" % (getattr(finder, "MAC_MIRROR_PASS_STAMP_FILE_NAME", None),
                 getattr(mirror, "MIRROR_PASS_STAMP_FILE_NAME", None)))

check("the machine test is the locator's: the host name before its first dot is ned-box",
      callable(real_running_on_ned_box)
      and real_running_on_ned_box("ned-box") and real_running_on_ned_box("ned-box.lan")
      and not real_running_on_ned_box("Els-MacBook-Pro.local") and not real_running_on_ned_box("ned-boxer"))
check("... and with no name given it reads this machine's",
      callable(real_running_on_ned_box)
      and real_running_on_ned_box() == (socket.gethostname().split(".")[0] == "ned-box"))

# --------------------------------------------------------------------------
# Time Machine — the surface with the password wall
# --------------------------------------------------------------------------

DESTINATION_INFO = (0, "Name          : My Passport for Mac\nKind          : Local\n"
                       "Mount Point   : /Volumes/My Passport for Mac\nID            : 8A26\n", "")
DISKUTIL_MOUNTED = (0, "   Device Node:               /dev/disk5s2\n"
                       "   Volume Name:               My Passport for Mac\n"
                       "   Mount Point:               /Volumes/My Passport for Mac\n", "")
SNAPSHOT_LIST = (0, "|   Name:        com.apple.TimeMachine.2026-08-12-202035.backup\n"
                    "|   Name:        com.apple.TimeMachine.2026-08-13-183101.backup\n"
                    "|   Name:        com.apple.TimeMachine.2026-08-15-152236.backup\n", "")

tm_no_password = FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (1, "", "sudo: a password is required\n")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_no_password)
check("Time Machine without a password is UNAVAILABLE, never NOT FOUND",
      report.status == UNAVAILABLE,
      "an agent told 'not found' stops looking; the file may well be in there")
check("it says plainly that this is a wall and not an empty result",
      any("not an empty result" in l for l in report.lines), str(report.lines))
check("it hands over the exact sudo command to run",
      any("mount_apfs" in c and "-o ro" in c for c in report.recovery), str(report.recovery))
# The range line legitimately names the newest snapshot on the disk; the snapshot
# offered first is the newest one at or before the date git last held the file.
check("the first snapshot not searched is the newest one at or before git's date",
      "first snapshot not searched: com.apple.TimeMachine.2026-08-13-183101.backup" in report.lines,
      str(report.lines))
# Codex finding 48c665e7fc8f on pull request 6597: the next to try follows the search's own order.
check("with a git date, the next to try is the next in the search's order, the next older one before any newer",
      "next to try, in the same order: com.apple.TimeMachine.2026-08-12-202035.backup" in report.lines,
      str(report.lines))

report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", (1, "", "diskutil: injected listing failure")),
]))
check("Time Machine whose snapshot listing fails is UNAVAILABLE, with diskutil's words",
      report.status == UNAVAILABLE and any("injected listing failure" in l for l in report.lines), str(report.lines))

# Without a git date the newest snapshot is all we have, and it may postdate the
# deletion — the failure mode found by running the real script with --skip git.
tm_no_date = FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (1, "", "sudo: a password is required\n")),
])
undated = finder.search_time_machine("a/b.md", newest_date_held=None, runner=tm_no_date)
check("with no git date, the report admits the newest snapshot may postdate the deletion",
      any("may postdate the deletion" in l for l in undated.lines), str(undated.lines))
check("with no git date, the next to try is the next OLDER snapshot",
      "next to try, in the same order: com.apple.TimeMachine.2026-08-13-183101.backup" in undated.lines,
      str(undated.lines))
check("the device node comes from the volume name at runtime, never a remembered one",
      any("diskutil info" in c for c in tm_no_password.calls))

tm_absent = FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", (1, "", "Could not find disk: My Passport for Mac")),
])
report = finder.search_time_machine("a/b.md", runner=tm_absent)
check("a failed diskutil info is UNAVAILABLE with diskutil's words and exit code, and says to reconnect a "
      "disconnected disk",
      report.status == UNAVAILABLE
      and report.lines == ["the backup disk 'My Passport for Mac' could not be looked up — diskutil info "
                           "'My Passport for Mac' exited 1 — Could not find disk: My Passport for Mac",
                           "if the disk is not connected to this Mac, reconnect it and re-run"],
      str(report.lines))

report = finder.search_time_machine("a/b.md", runner=FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", (1, "Could not find disk: My Passport for Mac\n", "")),
]))
check("a failed diskutil info that writes its words to stdout keeps them",
      any(l.endswith("exited 1 — Could not find disk: My Passport for Mac") for l in report.lines),
      str(report.lines))

DISKUTIL_UNMOUNTED = (0, "   Device Node:               /dev/disk5s2\n"
                         "   Volume Name:               My Passport for Mac\n", "")
mount_attempts = {"n": 0}


class RemountRunner(FakeRunner):
    """Attached but unmounted; `diskutil mount` succeeds on the second look."""

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        self.calls.append(joined)
        if "diskutil mount" in joined:
            mount_attempts["n"] += 1
            return (0, "Volume mounted\n", "")
        if "diskutil info" in joined:
            return DISKUTIL_MOUNTED if mount_attempts["n"] else DISKUTIL_UNMOUNTED
        return FakeRunner.__call__(self, argv, timeout, cwd)


tm_remount = RemountRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (1, "", "sudo: a password is required\n")),
])
report = finder.search_time_machine("a/b.md", runner=tm_remount)
check("an attached-but-unmounted disk is mounted rather than given up on",
      mount_attempts["n"] == 1 and report.status == UNAVAILABLE and
      any("password" in l for l in report.lines),
      "should get past the mount and stop at the password wall, not at the mount")

mount_attempts["n"] = 0


class RefusesToMountRunner(RemountRunner):
    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if "diskutil mount" in joined:
            self.calls.append(joined)
            return (1, "", "Volume on disk5s2 failed to mount\n")
        if "diskutil info" in joined:
            self.calls.append(joined)
            return DISKUTIL_UNMOUNTED
        return FakeRunner.__call__(self, argv, timeout, cwd)


class LookupFailsAfterMountRunner(RemountRunner):
    """Attached but unmounted; `diskutil mount` succeeds, then `diskutil info` fails."""

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if "diskutil info" in joined and mount_attempts["n"]:
            self.calls.append(joined)
            return (1, "", "diskutil: injected lookup failure")
        return RemountRunner.__call__(self, argv, timeout, cwd)


report = finder.search_time_machine("a/b.md", runner=LookupFailsAfterMountRunner(
    [("tmutil destinationinfo", DESTINATION_INFO)]))
mount_attempts["n"] = 0
check("a diskutil info that fails after diskutil mount is UNAVAILABLE with diskutil's words, not 'will not mount'",
      report.status == UNAVAILABLE
      and report.lines == ["the backup disk 'My Passport for Mac' could not be looked up after diskutil mount — "
                           "diskutil info 'My Passport for Mac' exited 1 — diskutil: injected lookup failure"]
      and report.recovery == [],
      "%s %s" % (report.lines, report.recovery))

tm_wont_mount = RefusesToMountRunner([("tmutil destinationinfo", DESTINATION_INFO)])
report = finder.search_time_machine("a/b.md", runner=tm_wont_mount)
check("a disk that refuses to mount reports diskutil's own words",
      report.status == UNAVAILABLE and any("failed to mount" in l for l in report.lines),
      str(report.lines))

# Warm sudo: the branch that actually opens snapshots. The first version's
# probe returned None for a mount that failed AND for a file that was absent,
# so a mount_apfs refusal rendered as "searched ... and did not find it".
TM_MOUNT = finder.TIME_MACHINE_READONLY_MOUNT_POINT

# WHERE A MOUNTED TIME MACHINE SNAPSHOT ACTUALLY KEEPS FILES. Measured on this
# Mac's backup volume 2026-08-31 by mounting one read-only and listing it: the
# root holds one <stamp>.backup directory, 87 <stamp>.previous, two
# .interrupted and backup_manifest.plist, and NO /Users at all. These two
# constants are written out by hand from that measurement rather than built by
# calling the function under test, so the test would still catch the function
# changing its mind.
TM_NEWEST_SNAPSHOT = "com.apple.TimeMachine.2026-08-13-183101.backup"
TM_DATA_ROOT = TM_MOUNT + "/2026-08-13-183101.backup/Data"
TM_OLDER_DATA_ROOT = TM_MOUNT + "/2026-08-12-202035.backup/Data"
# Prefix form: the fixture answers for either candidate's root, and the
# assertions below pin which root the commands actually named.
TM_FIND = "find %s" % TM_MOUNT
TM_LAID_OUT = ("test -d " + TM_MOUNT, (0, "", ""))

WARM = [
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (0, "", "")),
    # The release is unprivileged and is `diskutil unmount`, not `umount`:
    # the fixture must not answer a command the script no longer runs.
    ("diskutil unmount", (0, "", "")),
    TM_LAID_OUT,
]
tm_mount_refused = FakeRunner(WARM + [
    ("sudo -n mount_apfs", (1, "", "mount_apfs: volume could not be mounted: Resource busy\n")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_mount_refused)
check("a snapshot that will not mount is UNAVAILABLE, never 'searched ... and did not find it'",
      report.status == UNAVAILABLE and not any("did not find it" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... naming the snapshot and quoting mount_apfs",
      any(l.startswith("could not search com.apple.TimeMachine.2026-08-13-183101.backup") and "Resource busy" in l
          for l in report.lines),
      str(report.lines))
check("... and handing over the manual mount command for it",
      any("mount_apfs -o ro -s com.apple.TimeMachine.2026-08-13-183101.backup" in c for c in report.recovery),
      str(report.recovery))
check("a refused mount is not followed by an umount of it",
      not any("umount" in c for c in tm_mount_refused.calls), str(tm_mount_refused.calls))

tm_warm_miss = FakeRunner(WARM + [
    ("sudo -n mount_apfs", (0, "", "")),
    (TM_FIND, (0, "", "")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_warm_miss)
check("with warm sudo, snapshots that mount and lack the file are NOT FOUND, naming what was searched: those at "
      "or before git's date newest first, then the newer one",
      report.status == NOT_FOUND and any(l.startswith("searched com.apple.TimeMachine.2026-08-13-183101.backup, "
                                                       "com.apple.TimeMachine.2026-08-12-202035.backup, "
                                                       "com.apple.TimeMachine.2026-08-15-152236.backup and did not find it")
                                         for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("every mounted snapshot is released afterwards, with diskutil unmount and no sudo",
      sum(1 for c in tm_warm_miss.calls if c == "diskutil unmount " + TM_MOUNT) == 3
      and not any(c.startswith("sudo") and "umount" in c for c in tm_warm_miss.calls),
      str(tm_warm_miss.calls))

report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14",
                                    snapshot_limit=1, runner=tm_warm_miss)
check("a miss after checking one of three eligible snapshots is incomplete and gives the larger limit",
      report.status == UNAVAILABLE and "--time-machine-snapshot-limit 3" in " ".join(report.lines),
      (report.status, report.lines))

tm_warm_hit = FakeRunner(WARM + [
    ("sudo -n mount_apfs", (0, "", "")),
    (TM_FIND, (0, TM_DATA_ROOT + "/Users/el/Projects/nedsnodes/a/b.md\n", "")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_warm_hit)
check("with warm sudo, a hit is FOUND with the path inside the snapshot and a cp into the found-copies folder",
      report.status == FOUND and any("holds /Users/el/Projects/nedsnodes/a/b.md" in l for l in report.lines)
      and any(("cp -n " + TM_DATA_ROOT + "/Users/el/Projects/nedsnodes/a/b.md "
               + finder.found_copies_folder().path + "/timemachine-") in c for c in report.recovery),
      "%s %s %s" % (report.status, report.lines, report.recovery))
check("... and its printed mount may ask for the password, since a warm credential can expire before it runs",
      report.copy_command_may_ask_password, str(report.copy_command_may_ask_password))

# With no git date, as build_report gives Time Machine when git's date is for another file, every snapshot is
# searched newest first. With git's date, a snapshot newer than it is searched after the older ones, since the file
# can change after its last commit; one the limit cuts is reported unsearched, never as a miss.
TM_NEWER_DATA_ROOT = TM_MOUNT + "/2026-08-15-152236.backup/Data"
tm_hit_only_after_git_date = FakeRunner(WARM + [
    ("sudo -n mount_apfs", (0, "", "")),
    ("test -e " + TM_NEWER_DATA_ROOT + "/Users/el/elsewhere/x.md", (0, "", "")),
    ("test -e", (1, "", "")),
])
report = finder.search_time_machine("/Users/el/elsewhere/x.md", runner=tm_hit_only_after_git_date)
check("with no git date, a copy held only in the newest snapshot is FOUND, and that snapshot is searched first",
      report.status == FOUND and any("2026-08-15-152236.backup holds" in l for l in report.lines)
      and [c.split()[-3] for c in tm_hit_only_after_git_date.calls if "mount_apfs" in c][:1]
      == ["com.apple.TimeMachine.2026-08-15-152236.backup"],
      "%s %s %s" % (report.status, report.lines, tm_hit_only_after_git_date.calls))
report = finder.search_time_machine("/Users/el/elsewhere/x.md", newest_date_held="2026-08-14",
                                    runner=tm_hit_only_after_git_date)
check("... and with git's date for the path searched, a copy held only in a snapshot newer than that date is "
      "FOUND, that snapshot searched last",
      report.status == FOUND and any("2026-08-15-152236.backup holds" in l for l in report.lines)
      and [c.split()[-3] for c in tm_hit_only_after_git_date.calls if "mount_apfs" in c][-1:]
      == ["com.apple.TimeMachine.2026-08-15-152236.backup"],
      "%s %s" % (report.status, report.lines))
report = finder.search_time_machine("/Users/el/elsewhere/x.md", newest_date_held="2026-08-14", snapshot_limit=2,
                                    runner=tm_hit_only_after_git_date)
check("... and when the limit cuts that newer snapshot, the search is UNAVAILABLE with the rerun line, not NOT FOUND",
      report.status == UNAVAILABLE and "--time-machine-snapshot-limit 3" in " ".join(report.lines),
      "%s %s" % (report.status, report.lines))
# Codex's case on pull request 6597: snapshots of Aug 9 and Aug 12, git's date Aug 10, the copy only in Aug 12.
tm_codex_newer_copy = FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", (0, "|   Name:        com.apple.TimeMachine.2026-08-09-101500.backup\n"
                                        "|   Name:        com.apple.TimeMachine.2026-08-12-101500.backup\n", "")),
    ("sudo -n true", (0, "", "")),
    ("diskutil unmount", (0, "", "")),
    TM_LAID_OUT,
    ("sudo -n mount_apfs", (0, "", "")),
    ("test -e " + TM_MOUNT + "/2026-08-12-101500.backup/Data/Users/el/elsewhere/x.md", (0, "", "")),
    ("test -e", (1, "", "")),
])
report = finder.search_time_machine("/Users/el/elsewhere/x.md", newest_date_held="2026-08-10",
                                    runner=tm_codex_newer_copy)
check("git's date Aug 10, snapshots of Aug 9 and Aug 12, the copy only in Aug 12: FOUND after searching both",
      report.status == FOUND and any("2026-08-12-101500.backup holds" in l for l in report.lines)
      and [c.split()[-3] for c in tm_codex_newer_copy.calls if "mount_apfs" in c]
      == ["com.apple.TimeMachine.2026-08-09-101500.backup", "com.apple.TimeMachine.2026-08-12-101500.backup"],
      "%s %s %s" % (report.status, report.lines, tm_codex_newer_copy.calls))

# Codex finding 1d00a0156003 on pull request 6597: with every snapshot newer than git's date, the newer ones still go
# oldest first, as the docstring says; a snapshot whose name holds no date goes last, not first.
ordered, order_line = finder._time_machine_candidates(
    ["com.apple.TimeMachine.2026-08-25-101500.backup", "com.apple.TimeMachine.2026-08-11-101500.backup",
     "undated.backup"], "2026-08-10")
check("with every snapshot newer than git's date, they go oldest first, and one with no date in its name goes last",
      ordered == ["com.apple.TimeMachine.2026-08-11-101500.backup", "com.apple.TimeMachine.2026-08-25-101500.backup",
                  "undated.backup"] and "2026-08-10" in order_line,
      "%s %s" % (ordered, order_line))
ordered, _ = finder._time_machine_candidates(
    ["undated.backup", "com.apple.TimeMachine.2026-08-09-101500.backup"], "2026-08-10")
check("... and a snapshot whose date cannot be read from its name never counts as one before git's date",
      ordered == ["com.apple.TimeMachine.2026-08-09-101500.backup", "undated.backup"], str(ordered))

# Codex finding 5e705a4c1d31 on pull request 6597: git's date Aug 10, the copy in Aug 9, and sudo refusing the Aug 12
# mount for want of a password, as when a warm credential runs out partway through the run.
def late_refusal(argv):
    if "com.apple.TimeMachine.2026-08-12-101500.backup" in argv:
        return 1, "", "sudo: a password is required\n"
    return 0, "", ""


tm_late_refusal = FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", (0, "|   Name:        com.apple.TimeMachine.2026-08-09-101500.backup\n"
                                        "|   Name:        com.apple.TimeMachine.2026-08-12-101500.backup\n"
                                        "|   Name:        com.apple.TimeMachine.2026-08-14-101500.backup\n", "")),
    ("sudo -n true", (0, "", "")),
    ("diskutil unmount", (0, "", "")),
    TM_LAID_OUT,
    ("sudo -n mount_apfs", late_refusal),
    ("test -e " + TM_MOUNT + "/2026-08-09-101500.backup/Data/Users/el/elsewhere/x.md", (0, "", "")),
    ("test -e", (1, "", "")),
])
report = finder.search_time_machine("/Users/el/elsewhere/x.md", newest_date_held="2026-08-10", runner=tm_late_refusal)
check("a password refusal after a hit keeps the hit and its copy command, and lists the later snapshots as not searched",
      report.status == FOUND and any("2026-08-09-101500.backup holds" in l for l in report.lines)
      and any("mount_apfs" in c and "2026-08-09-101500" in c for c in report.recovery)
      and any("could not search com.apple.TimeMachine.2026-08-12-101500.backup" in l and "password" in l
              for l in report.lines)
      and any("could not search com.apple.TimeMachine.2026-08-14-101500.backup" in l for l in report.lines),
      "%s %s %s" % (report.status, report.lines, report.recovery))
check("... and no snapshot is mounted after the refusal",
      [c.split()[-3] for c in tm_late_refusal.calls if "mount_apfs" in c]
      == ["com.apple.TimeMachine.2026-08-09-101500.backup", "com.apple.TimeMachine.2026-08-12-101500.backup"],
      str(tm_late_refusal.calls))

# The same refusal after a miss: the wall names the refused snapshot, not the one already searched, and its next to
# try is the next in the search's order (Codex finding 48c665e7fc8f).
tm_late_refusal_after_miss = FakeRunner([(needle, answer) for needle, answer in tm_late_refusal.table
                                         if not needle.startswith("test -e " + TM_MOUNT)])
report = finder.search_time_machine("/Users/el/elsewhere/x.md", newest_date_held="2026-08-10",
                                    runner=tm_late_refusal_after_miss)
check("a password refusal after a miss is the wall, naming the refused snapshot and the one searched before it",
      report.status == UNAVAILABLE and any("this is a real wall" in l for l in report.lines)
      and "first snapshot not searched: com.apple.TimeMachine.2026-08-12-101500.backup" in report.lines
      and "next to try, in the same order: com.apple.TimeMachine.2026-08-14-101500.backup" in report.lines
      and any(l.startswith("searched com.apple.TimeMachine.2026-08-09-101500.backup") for l in report.lines)
      and any("2026-08-12-101500" in c for c in report.recovery),
      "%s %s %s" % (report.status, report.lines, report.recovery))

tm_find_fails = FakeRunner(WARM + [
    ("sudo -n mount_apfs", (0, "", "")),
    (TM_FIND, (1, "", "find: " + TM_DATA_ROOT + "/Users: No such file or directory\n")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_find_fails)
check("a mounted snapshot whose find fails is UNAVAILABLE quoting find, never a miss",
      report.status == UNAVAILABLE and any("find said" in l and "No such file" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# THE BLOCKING DEFECT OF PR #223, pinned. The probe tested <mount><absolute
# path> and the find ran over <mount>/Users — neither of which exists in a
# mounted snapshot of this backup volume. With the sudoers rule installed the
# mount succeeds, so the wrong root turned an honest UNAVAILABLE into
# "2 of 2 candidates searched ... and did not find it", exit 1, for
# /Users/el/Projects/nedsnodes/README.md, which is 6130 bytes in the backup.
check("the find runs under <stamp>.backup/Data/Users, never at the mount point's own root",
      any(c.startswith("find " + TM_DATA_ROOT + "/Users") for c in tm_warm_hit.calls)
      and not any(c.startswith("find " + TM_MOUNT + "/Users") for c in tm_warm_hit.calls),
      str([c for c in tm_warm_hit.calls if c.startswith("find")]))

tm_absolute = FakeRunner(WARM + [
    ("sudo -n mount_apfs", (0, "", "")),
    ("test -e " + TM_DATA_ROOT + "/Users/el/Projects/nedsnodes/README.md", (0, "", "")),
    ("test -e", (1, "", "")),
])
report = finder.search_time_machine("/Users/el/Projects/nedsnodes/README.md",
                                    newest_date_held="2026-08-14", runner=tm_absolute)
check("an absolute path is tested under <stamp>.backup/Data too, so a file that IS there is FOUND",
      report.status == FOUND
      and any("holds /Users/el/Projects/nedsnodes/README.md" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... and the cp handed back reads from that root, not from the mount point",
      any(("cp -n " + TM_DATA_ROOT + "/Users/el/Projects/nedsnodes/README.md ") in c
          for c in report.recovery),
      str(report.recovery))

# A snapshot that mounts but is not laid out this way was NOT searched. Calling
# it a miss is the conflation the honesty contract forbids, and is precisely how
# the wrong-root probe failed.
tm_unexpected_layout = FakeRunner(WARM[:-1] + [
    ("test -d", (1, "", "")),
    ("sudo -n mount_apfs", (0, "", "")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_unexpected_layout)
check("a snapshot with no <stamp>.backup/Data is UNAVAILABLE, never searched-and-not-found",
      report.status == UNAVAILABLE and not any("did not find it" in l for l in report.lines)
      and any("keeps its files under <stamp>.backup/Data" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))

# `diskutil unmount`'s exit code was discarded here while the local-snapshot
# twin checked it. The mount point is fixed by the sudoers rule, so one snapshot
# left mounted refuses every later run of this script.
class TimeMachineReleaseFailsRunner(FakeRunner):
    """Mounts and searches fine; the release will not go through."""

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if joined.startswith("diskutil unmount"):
            self.calls.append(joined)
            return (1, "", "umount(%s): Resource busy -- try 'diskutil unmount'\n" % TM_MOUNT)
        return FakeRunner.__call__(self, argv, timeout, cwd)


tm_stuck = TimeMachineReleaseFailsRunner(WARM + [
    ("sudo -n mount_apfs", (0, "", "")),
    (TM_FIND, (0, "", "")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_stuck)
check("a Time Machine snapshot that will not release is named, with the mount point it holds",
      any(TM_NEWEST_SNAPSHOT + " stayed mounted on " + TM_MOUNT in l and "Resource busy" in l
          for l in report.lines),
      str(report.lines))
check("... and the walk stops rather than filing every later candidate under the same refusal",
      sum(1 for c in tm_stuck.calls if c.startswith("sudo -n mount_apfs")) == 1,
      str(tm_stuck.calls))
check("... and the command that frees the mount point comes back with the report",
      "diskutil unmount " + TM_MOUNT in report.recovery, str(report.recovery))

# A failed release is reported even when an earlier candidate is already unsearched, since its mount was
# refused: the clear command at the head of the recovery needs that line to explain it.
tm_refused_then_stuck = TimeMachineReleaseFailsRunner(WARM + [
    ("mount_apfs -o ro -s com.apple.TimeMachine.2026-08-13-183101.backup", (1, "", "mount_apfs: Resource busy\n")),
    ("sudo -n mount_apfs", (0, "", "")),
    (TM_FIND, (0, "", "")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", snapshot_limit=2,
                                    runner=tm_refused_then_stuck)
check("a Time Machine release that fails after an earlier candidate's mount was refused is still named",
      any(l.startswith("could not search com.apple.TimeMachine.2026-08-13-183101.backup") for l in report.lines)
      and any(" stayed mounted on " + TM_MOUNT in l and "Resource busy" in l and not l.startswith("could not")
              for l in report.lines)
      and report.recovery[:1] == ["diskutil unmount " + TM_MOUNT],
      "%s %s" % (report.lines, report.recovery))

tm_one_refused = FakeRunner(WARM + [
    ("mount_apfs -o ro -s com.apple.TimeMachine.2026-08-13-183101.backup", (1, "", "mount_apfs: Resource busy\n")),
    ("sudo -n mount_apfs", (0, "", "")),
    (TM_FIND, (0, "", "")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_one_refused)
check("one refused mount among searched-and-empty snapshots is UNAVAILABLE, listing both",
      report.status == UNAVAILABLE
      and any(l.startswith("could not search com.apple.TimeMachine.2026-08-13") for l in report.lines)
      and any(l == "searched com.apple.TimeMachine.2026-08-12-202035.backup, "
                   "com.apple.TimeMachine.2026-08-15-152236.backup and did not find it" for l in report.lines),
      "%s %s" % (report.status, report.lines))

tm_none = FakeRunner([("tmutil destinationinfo", (0, "", ""))])
report = finder.search_time_machine("a/b.md", runner=tm_none)
check("no configured destination is UNAVAILABLE, saying so without naming the machine a Mac",
      report.status == UNAVAILABLE
      and report.lines == ["no Time Machine destination is configured on this machine"], repr(report.lines))

report = finder.search_time_machine("a/b.md", runner=FakeRunner(
    [("tmutil destinationinfo", (1, "", "tmutil: injected failure"))]))
check("a failed tmutil destinationinfo is UNAVAILABLE with tmutil's words and exit code, not 'no destination'",
      report.status == UNAVAILABLE
      and report.lines == ["tmutil destinationinfo exited 1 — tmutil: injected failure"], repr(report.lines))

check("arguments_without_repo leaves out --repo with its value, and --repo=, keeping every other argument",
      finder.arguments_without_repo(["a.md", "--repo", "/r", "--skip", "box", "--repo=/s"]) == ["a.md", "--skip", "box"],
      repr(finder.arguments_without_repo(["a.md", "--repo", "/r", "--skip", "box", "--repo=/s"])))

check("arguments_without_repo keeps every argument after a -- separator, a path named --repo included",
      finder.arguments_without_repo(["--repo", "/r", "--", "--repo", "x.md"]) == ["--", "--repo", "x.md"],
      finder.arguments_without_repo(["--repo", "/r", "--", "--repo", "x.md"]))

for abbreviated in (["--rep", "/x"], ["--rep=/x"]):
    refused = subprocess.run([sys.executable, str(Path(finder.__file__).resolve())] + abbreviated + ["/x/a.md"],
                             capture_output=True, text=True, timeout=60)
    check("the abbreviated option %s is refused as unrecognized, so it cannot set --repo behind "
          "arguments_without_repo's back" % abbreviated[0],
          refused.returncode == 2 and "unrecognized arguments: %s" % abbreviated[0] in refused.stderr,
          "exit %s\n%s" % (refused.returncode, refused.stderr))

message = finder.build_tool_message_to_agent_printed_when_git_cannot_find_the_repository_top_level_from_surfaces_skip_left_in_exit_codes_and_repo_rerun_command("/r", "/r/a.md", "planted failure", {"reflog"}, "python3 p")
check("with only git reflog skipped, the git-failure message names the git surface alone and keeps exit 3 for no find",
      "The git surface cannot search, and its result line will say UNAVAILABLE for this failure; --skip left out "
      "the other git surface." in message
      and "If no surface finds the path, this program exits 3, for an incomplete search." in message, message)

report = finder.search_time_machine("a/b.md", runner=FakeRunner(
    [("tmutil destinationinfo", (127, "", "tmutil: not found on this machine"))]))
check("a machine without tmutil, such as ned-box, is UNAVAILABLE because Time Machine exists only on macOS",
      report.status == UNAVAILABLE
      and report.lines == ["tmutil: not found on this machine, and Time Machine exists only on macOS, so this "
                           "machine has no Time Machine backup to search"], repr(report.lines))

# --------------------------------------------------------------------------
# the assembled report
# --------------------------------------------------------------------------

reports = [
    finder.SurfaceReport("git", FOUND, ["x"], ["git show abc:x"]),
    finder.SurfaceReport("timeshift", NOT_FOUND, ["searched"]),
    finder.SurfaceReport("time machine", UNAVAILABLE, ["needs your password"]),
]
text = finder.render("a/b.md", reports)
check("the summary names what was recoverable", "Recoverable from: git" in text, text)
check("the summary separates 'could not search' from 'not found'",
      "Could NOT search: time machine" in text and "not 'not found'" in text, text)

reports_all_blocked = [finder.SurfaceReport("git", NOT_FOUND, ["searched"])]
text = finder.render("a/b.md", reports_all_blocked)
check("a wholly empty search says so without claiming the file never existed",
      "No surface that could be searched has it." in text, text)

# --------------------------------------------------------------------------
# main(): the exit code is the same three-outcome contract, for wrappers
# that branch on $?. The first version returned 1 — "every surface that could
# be searched came back empty" — for a run in which no surface could be
# searched at all.
# --------------------------------------------------------------------------


def run_main(argv, runner):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = finder.main(argv, runner=runner)
    return code, out.getvalue()


tm_only = ["a/b.md", "--skip", "localsnapshots", "--skip", "git", "--skip", "reflog",
           "--skip", "transcripts", "--skip", "timeshift", "--skip", "logstore"]
code, output = run_main(tm_only + ["--time-machine-snapshot-limit", "1"], tm_warm_miss)
check("a limited Time Machine path search exits incomplete with the limit for a full search",
      code == 3 and "--time-machine-snapshot-limit 3" in output, (code, output))

NOT_A_REPO = ("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git"))

searched_by_timeshift = []
real_search_timeshift = finder.search_timeshift
real_running_on_ned_box = finder.running_on_ned_box
finder.running_on_ned_box = lambda hostname=None: True
exact_paths_given_timeshift = []
finder.search_timeshift = lambda wanted, *arguments, **keywords: (
    searched_by_timeshift.append(wanted) or exact_paths_given_timeshift.append(keywords.get("exact_path"))
    or finder.SurfaceReport("timeshift", NOT_FOUND, ["searched"]))
try:
    with tempfile.TemporaryDirectory() as checkout:
        checkout = os.path.realpath(checkout)
        run_main([checkout + "/scripts/x.py", "--repo", checkout, "--transcripts-dir", "/nonexistent",
                  "--box-ssh-host", "", "--skip", "timemachine", "--skip", "localsnapshots"],
                 FakeRunner([("rev-parse --show-toplevel", top_level_is_the_directory_given)]))
        Path(checkout, "real").mkdir()
        os.symlink(checkout + "/real", checkout + "/link")
        run_main([checkout + "/link/x.md", "--repo", checkout, "--transcripts-dir", "/nonexistent",
                  "--box-ssh-host", "", "--skip", "timemachine", "--skip", "localsnapshots"],
                 FakeRunner([("rev-parse --show-toplevel", top_level_is_the_directory_given)]))
        run_main(["scripts/x.py", "--repo", checkout, "--transcripts-dir", "/nonexistent",
                  "--box-ssh-host", "", "--skip", "timemachine", "--skip", "localsnapshots"],
                 FakeRunner([("rev-parse --show-toplevel", top_level_is_the_directory_given)]))
finally:
    finder.search_timeshift = real_search_timeshift
    finder.running_on_ned_box = real_running_on_ned_box
check("a full path inside --repo reaches Timeshift whole, so it is tested in every snapshot, while the git surfaces "
      "get it repo-relative",
      len(searched_by_timeshift) == 3 and searched_by_timeshift[0] == [checkout + "/scripts/x.py"],
      str(searched_by_timeshift))
check("a full path inside --repo that crosses a symlink reaches Timeshift as typed and as the symlink leads, since a "
      "snapshot may hold the file under either",
      len(searched_by_timeshift) == 3
      and searched_by_timeshift[1] == [checkout + "/link/x.md", checkout + "/real/x.md"],
      str(searched_by_timeshift))
check("a repo-relative path reaches Timeshift repo-relative, with the full path it names in --repo, which the "
      "list's matches rank first", searched_by_timeshift[2:] == ["scripts/x.py"]
      and exact_paths_given_timeshift[2:] == [checkout + "/scripts/x.py"],
      "%s %s" % (searched_by_timeshift, exact_paths_given_timeshift))
code, text = run_main(["a/b.md", "--repo", "/nonexistent-not-a-repo", "--transcripts-dir", "/nonexistent",
                       "--box-ssh-host", "", "--skip", "timemachine", "--skip", "localsnapshots"],
                      FakeRunner([NOT_A_REPO]))
check("exit 3 when no surface could be searched (git, its reflog, the log-store, transcripts, timeshift all UNAVAILABLE)",
      code == 3 and "Could NOT search: git, git reflog, log-store, transcripts, timeshift" in text,
      "exit=%s\n%s" % (code, text))
git_failure_argv = ["/repo/a/b.md", "--repo", "/repo", "--transcripts-dir", "/nonexistent",
                    "--box-ssh-host", "", "--skip", "timemachine", "--skip", "localsnapshots"]
main_errors = io.StringIO()
with contextlib.redirect_stderr(main_errors):
    code, text = run_main(git_failure_argv,
                          FakeRunner([("rev-parse --git-dir", (0, ".git\n", "")), TOP_LEVEL_FAILS]))
check("an absolute path git cannot make repo-relative is searched as that absolute path, with git's words on stderr",
      code == 3 and "Searching every history the Mac and ned-box keep for: /repo/a/b.md" in text
      and "unable to read index" in main_errors.getvalue(),
      "exit=%s\n%s\n%s" % (code, text, main_errors.getvalue()))
check("... and the docstring's exit-code block promises exactly that",
      "3 when" in finder.__doc__ and "could NOT be searched" in finder.__doc__)
check("... and the git-failure lines tell the agent to rerun the very command it ran, every argument included",
      finder.rerun_command(git_failure_argv) in main_errors.getvalue()
      and "--repo /repo" in finder.rerun_command(git_failure_argv),
      main_errors.getvalue())


class StreamRecordingWritesAndFlushes(io.StringIO):
    """io.StringIO's flush does nothing, so a capture made with it cannot tell whether main flushed."""

    def __init__(self, name, events):
        super().__init__()
        self.name, self.events = name, events

    def write(self, text):
        self.events.append((self.name, "write", text))
        return super().write(text)

    def flush(self):
        self.events.append((self.name, "flush", ""))


stream_events = []
with contextlib.redirect_stderr(StreamRecordingWritesAndFlushes("stderr", stream_events)), \
        contextlib.redirect_stdout(StreamRecordingWritesAndFlushes("stdout", stream_events)):
    finder.main(git_failure_argv, runner=FakeRunner([("rev-parse --git-dir", (0, ".git\n", "")), TOP_LEVEL_FAILS]))
git_failure_written = next((i for i, (name, kind, text) in enumerate(stream_events)
                            if name == "stderr" and kind == "write" and "unable to read index" in text), None)
header_written = next((i for i, (name, kind, text) in enumerate(stream_events)
                       if name == "stdout" and kind == "write" and "Searching every history" in text), None)
check("... and the git-failure lines are flushed to stderr before the header is written to stdout, "
      "so a block-buffered stderr cannot print them after the search results",
      git_failure_written is not None and header_written is not None
      and ("stderr", "flush", "") in stream_events[git_failure_written:header_written],
      stream_events)

code, text = run_main(["a/b.md", "--repo", "/repo", "--skip", "transcripts", "--skip", "box",
                       "--skip", "timemachine", "--skip", "localsnapshots"],
                      git_absent)
check("exit 1 only when every surface that ran was searched and none has it",
      code == 1 and "Could NOT search" not in text, "exit=%s\n%s" % (code, text))

code, text = run_main(["md-review-records/x/dispositions.md", "--repo", "/repo", "--skip", "transcripts",
                       "--skip", "box", "--skip", "timemachine", "--skip", "localsnapshots"], git_found)
check("exit 4 when a surface FOUND it but its version could not be copied, here because /repo is a fake",
      code == finder.EXIT_FOUND_BUT_NOT_COPIED and "Recoverable from: git." in text
      and "could NOT copy merge0123:md-review-records/x/dispositions.md in /repo — git exited" in text,
      "exit=%s\n%s" % (code, text))
check("... and the docstring's exit-code block promises exit 4 for that",
      "4 when a surface FOUND it" in finder.__doc__)
real_fetch = finder.fetch_bytes
finder.fetch_bytes = lambda argv: (0, b"the dispositions\n", "")
try:
    code, text = run_main(["md-review-records/x/dispositions.md", "--repo", "/repo", "--skip", "transcripts",
                           "--skip", "box", "--skip", "timemachine", "--skip", "localsnapshots"], git_found)
finally:
    finder.fetch_bytes = real_fetch
check("exit 0 when a surface FOUND it and its version was copied",
      code == 0 and "Recoverable from: git." in text and "copied to " in text, "exit=%s\n%s" % (code, text))

mixed = FakeRunner([
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "\n", "")),
    ("--name-only", (0, "docs/other.md\0", "")),
    ("ssh", (255, "", "ssh: connect to host ned-box port 22: No route to host\n")),
])
code, text = run_main(["a/b.md", "--repo", "/repo", "--skip", "transcripts", "--skip", "timemachine",
                       "--skip", "localsnapshots"], mixed)
check("exit 3 when git was searched and empty but the box could not be reached (not exhaustive)",
      code == 3 and "Could NOT search: log-store, timeshift" in text, "exit=%s\n%s" % (code, text))

check("exit_status: no surface at all is 3, not 1", finder.exit_status([]) == 3)

# The file's own Usage block once advertised --recover-to, which argparse
# rejected with exit 2. Every flag the docstring names must be one it takes.
documented_flags = sorted(set(re.findall(r"--[a-z][a-z-]+", finder.__doc__)))
help_out = io.StringIO()
with contextlib.redirect_stdout(help_out):
    try:
        finder.main(["--help"])
    except SystemExit:
        pass
accepted = set(re.findall(r"--[a-z][a-z-]+", help_out.getvalue()))
check("every flag the docstring names is one the parser accepts",
      documented_flags and all(flag in accepted for flag in documented_flags),
      "documented %s, accepted %s" % (documented_flags, sorted(accepted)))

code, text = run_main(["/repo/md-review-records/x/dispositions.md", "--repo", "/repo", "--skip", "transcripts",
                       "--skip", "box", "--skip", "timemachine", "--skip", "localsnapshots"], git_absolute)
check("the header shows the repo-relative form an absolute path was searched as",
      text.startswith("Searching every history the Mac and ned-box keep for: md-review-records/x/dispositions.md "
                      "(given as /repo/md-review-records/x/dispositions.md)"),
      text.splitlines()[0])


# --------------------------------------------------------------------------
# Each surface is printed the moment it answers. The 2026-09-19 run that
# `timeout 280` killed at 283 s printed nothing: the report was printed only
# after the last surface, and a killed process loses its pipe buffer.
# --------------------------------------------------------------------------


class RecordsWhatWasAnnouncedAtEachCall(FakeRunner):
    """A table runner that notes, at every command, which surfaces had been handed on so far."""

    def __init__(self, table, announced):
        FakeRunner.__init__(self, table)
        self.announced = announced
        self.announced_at_call = []

    def __call__(self, argv, timeout=None, cwd=None):
        self.announced_at_call.append((" ".join(argv), [r.surface for r in self.announced]))
        return FakeRunner.__call__(self, argv, timeout, cwd)


announced = []
recording = RecordsWhatWasAnnouncedAtEachCall([("rev-parse --git-dir", (128, "", "fatal: not a git repository (or any of the parent directories): .git")),
                                               ("ssh", (1, "", ""))], announced)
reports = finder.build_report("a/b.md", "/not-a-repo", "/nonexistent-transcripts", "nedlern@ned-box",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"localsnapshots", "timemachine"}, runner=recording,
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE, on_surface_done=announced.append)
timeshift_call = [seen for joined, seen in recording.announced_at_call if "timeshift/snapshots" in joined]
check("each surface is handed on before the next one starts searching",
      timeshift_call == [["git", "git reflog", "log-store", "transcripts"]]
      and [r.surface for r in announced] == [r.surface for r in reports],
      "%s %s" % (timeshift_call, [r.surface for r in announced]))

completed_table = [
    ("rev-parse --git-dir", (0, ".git\n", "")),
    ("rev-parse --show-toplevel", top_level_is_the_directory_given),
    ("log --all --full-history -1 --format=%H", (0, "abc123def\n", "")),
    ("log --all --full-history --format=%H|%P|%ct|%ad|%s",
     (0, "abc123def|00000000|1786708800|2026-08-14|retire review records\n", "")),
    ("ls-tree -z abc123def ", tree_holds_the_path),
    ("ssh", (255, "", "ssh: connect to host ned-box port 22: No route to host\n")),
]
streamed_args = ["md-review-records/x/dispositions.md", "--repo", "/repo", "--transcripts-dir", "/nonexistent",
                 "--box-ssh-host", "nedlern@ned-box", "--timeshift-snapshot-root", "/mnt/backup/timeshift/snapshots",
                 "--skip", "localsnapshots", "--skip", "timemachine"]
code, text = run_main(streamed_args, FakeRunner(completed_table))
reports = finder.build_report("md-review-records/x/dispositions.md", "/repo", "/nonexistent", "nedlern@ned-box",
                              "/mnt/backup/timeshift/snapshots", finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY,
                              skip={"localsnapshots", "timemachine"}, runner=FakeRunner(completed_table),
                              log_store_root=NO_LOG_STORE_ON_THIS_MACHINE)
check("a run that completes prints exactly the report it printed before streaming, summary last",
      text == finder.render("md-review-records/x/dispositions.md", reports) + "\n"
      and text.rstrip().splitlines()[-1].startswith("Could NOT search:"),
      "--- streamed ---\n%s--- render() ---\n%s" % (text, finder.render("md-review-records/x/dispositions.md", reports)))

# The real thing: the program as a child process with its stdout a pipe, as an
# agent's shell runs it, and a stand-in ssh that hangs, as a sleeping box does.
# The child is killed with SIGTERM to its process group, which is what
# `timeout` does.
#
# The child's running_on_ned_box() is its own and reads the real host name, so
# on the box it searches Timeshift and the Mac's transcripts copy in place. It
# is therefore given roots that exist on neither machine, on its command line
# alone: no FIND_DELETED_PATH_* variable reaches it. Those roots, not the
# kill's timing, are what keep it off the real backups.
with tempfile.TemporaryDirectory() as tmp:
    repo = git_fixture_repo(tmp)
    fake_bin = Path(tmp, "fake-bin")
    fake_bin.mkdir()
    Path(fake_bin, "ssh").write_text("#!/bin/sh\nexec sleep 60\n")
    os.chmod(str(Path(fake_bin, "ssh")), 0o755)
    Path(tmp, "transcripts").mkdir()
    no_timeshift_snapshot_root_on_either_machine = str(Path(tmp, "no-timeshift-snapshots"))
    streaming_child_options = [
        "a/b.md", "--repo", str(repo), "--transcripts-dir", str(Path(tmp, "transcripts")),
        "--box-ssh-host", "a-box-that-never-answers",
        "--log-store-root", NO_LOG_STORE_ON_THIS_MACHINE,
        "--timeshift-snapshot-root", no_timeshift_snapshot_root_on_either_machine,
        "--skip", "localsnapshots", "--skip", "timemachine", "--found-copies-root", FOUND_COPIES_SCRATCH]
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE") and not k.startswith("FIND_DELETED_PATH_")}
    env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
    # Checked before anything is started. An edit that drops one of these
    # options leaves the child, and main() below, the machine's own default, and
    # on the box both read the real one before any check after them could fail.
    # So nothing below runs unless every root the command line names is one this
    # case made or one that exists on neither machine.
    streaming_child_roots = {flag: (streaming_child_options[streaming_child_options.index(flag) + 1]
                                    if flag in streaming_child_options else None)
                             for flag in ("--transcripts-dir", "--log-store-root", "--timeshift-snapshot-root",
                                          "--found-copies-root")}
    streaming_child_roots_pinned = (
        streaming_child_roots["--transcripts-dir"] == str(Path(tmp, "transcripts"))
        and streaming_child_roots["--found-copies-root"] == FOUND_COPIES_SCRATCH
        and all(streaming_child_roots[flag] is not None and not os.path.exists(streaming_child_roots[flag])
                for flag in ("--log-store-root", "--timeshift-snapshot-root")))
    check("streaming child's command line, before it is started: its own transcripts directory and found-copies "
          "folder, and a log-store and Timeshift root that exist on neither machine",
          streaming_child_roots_pinned, "roots: %s" % streaming_child_roots)
    if streaming_child_roots_pinned:
        child = subprocess.Popen(
            [sys.executable, str(MODULE_PATH)] + streaming_child_options,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
        seen = b""
        deadline = time.monotonic() + 20
        while b"git reflog" not in seen and time.monotonic() < deadline:
            ready, _, _ = select.select([child.stdout], [], [], 0.5)
            if ready:
                chunk = os.read(child.stdout.fileno(), 65536)
                if not chunk:
                    break
                seen += chunk
        still_searching = child.poll() is None
        os.killpg(child.pid, signal.SIGTERM)
        rest, _ = child.communicate(timeout=30)
        printed = (seen + rest).decode("utf-8", "replace")
        check("streaming, real pipe: git's FOUND section is readable while the log-store's ssh is still hanging",
              still_searching and re.search(r"^git\s+FOUND$", seen.decode("utf-8", "replace"), re.M) is not None,
              "still searching: %s; read before the kill: %r" % (still_searching, seen))
        check("streaming, real pipe: a run killed mid-search keeps every section that had answered, and no summary",
              printed.startswith("Searching every history the Mac and ned-box keep for: a/b.md")
              and re.search(r"^git\s+FOUND$", printed, re.M) and re.search(r"^git reflog\s+NOT FOUND$", printed, re.M)
              and "Recoverable from" not in printed,
              repr(printed))

        # The same command line as the child would run it on the box and never
        # killed: main() in this process, with the child's environment and the
        # box's answer to running_on_ned_box(), and a runner that records every
        # command and starts none, so this check reaches no backup either.
        streaming_child_commands_as_on_the_box = FakeRunner([])
        environment_before_the_streaming_child_check = dict(os.environ)
        running_on_ned_box_before_the_streaming_child_check = finder.running_on_ned_box
        os.environ.clear()
        os.environ.update(env)
        finder.running_on_ned_box = lambda: True
        try:
            run_main(streaming_child_options, streaming_child_commands_as_on_the_box)
        finally:
            finder.running_on_ned_box = running_on_ned_box_before_the_streaming_child_check
            os.environ.clear()
            os.environ.update(environment_before_the_streaming_child_check)
        commands_the_child_would_start = streaming_child_commands_as_on_the_box.calls
        timeshift_probes = [c for c in commands_the_child_would_start if c.startswith("bash -c ")]
        real_roots_named = [root for root in (finder.DEFAULT_TIMESHIFT_SNAPSHOT_ROOT, finder.DEFAULT_LOG_STORE_ROOT,
                                              os.path.expanduser(finder.DEFAULT_TRANSCRIPTS_DIR))
                            if any(root in c for c in commands_the_child_would_start)]
        check("streaming child's command line: on the box and never killed, it would search Timeshift only under a root "
              "that exists on neither machine, and names no real Timeshift, log-store or transcripts root",
              len(timeshift_probes) == 1
              and ("ROOT=" + shlex.quote(no_timeshift_snapshot_root_on_either_machine)) in timeshift_probes[0]
              and not os.path.exists(no_timeshift_snapshot_root_on_either_machine)
              and not os.path.exists(NO_LOG_STORE_ON_THIS_MACHINE)
              and not real_roots_named,
              "real roots named: %s; commands: %s" % (real_roots_named, commands_the_child_would_start))


# --------------------------------------------------------------------------
# The fixed mount point, and the sudoers rule that fits it and nothing else
# --------------------------------------------------------------------------

SUDOERS_RULE_PATH = (MODULE_PATH.resolve().parent.parent / "config"
                     / "sudoers-mount-apfs-readonly-for-backup-recovery")
sudoers_text = SUDOERS_RULE_PATH.read_text() if SUDOERS_RULE_PATH.exists() else ""
alias_lines = [l for l in sudoers_text.splitlines() if l.startswith("Cmnd_Alias")]

check("the sudoers rule ships beside the code that depends on it", SUDOERS_RULE_PATH.exists(),
      "%s is missing, so the mount point below is pinned by a file nobody can read" % SUDOERS_RULE_PATH)
check("the rule permits exactly one command, and it is a read-only mount_apfs",
      len(alias_lines) == 1 and "/sbin/mount_apfs -o ro -s" in alias_lines[0],
      str(alias_lines))
check("the mount point the code uses is the one and only path the rule permits",
      len(alias_lines) == 1 and alias_lines[0].split()[-1] == TM_MOUNT,
      "rule ends %r, code uses %r — a mount anywhere else still asks for a password"
      % (alias_lines[0].split()[-1] if alias_lines else None, TM_MOUNT))
check("the fixed mount point is the /private/tmp path the rule was validated against",
      TM_MOUNT == "/private/tmp/nedschorus-backup-readonly-mount", TM_MOUNT)

# sudoers matches argument for argument, so the argv this script builds has to be
# the argv the rule spells: same flags, same order, that mount point last.
mount_calls = [c for c in tm_warm_miss.calls if "mount_apfs" in c]
check("the mount argv is exactly the shape the sudoers rule permits",
      mount_calls and mount_calls[0] ==
      "sudo -n mount_apfs -o ro -s com.apple.TimeMachine.2026-08-13-183101.backup "
      "/dev/disk5s2 " + TM_MOUNT,
      str(mount_calls[:1]))
check("the script mounts on the fixed path rather than only printing it",
      ("mkdir -p " + TM_MOUNT) in tm_warm_miss.calls, str(tm_warm_miss.calls))

tm_wall_paths = FakeRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (1, "", "sudo: a password is required\n")),
])
wall_report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_wall_paths)
hit_report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14",
                                        runner=FakeRunner(WARM + [
                                            ("sudo -n mount_apfs", (0, "", "")),
                                            (TM_FIND, (0, TM_DATA_ROOT + "/Users/el/a/b.md\n", "")),
                                        ]))
every_tm_command = wall_report.recovery + hit_report.recovery
check("no printed Time Machine command names any other mount point",
      every_tm_command and all(TM_MOUNT in c for c in every_tm_command)
      and not any("/tmp/tm-ro" in c for c in every_tm_command),
      str(every_tm_command))
check("the printed release is diskutil unmount and carries no sudo",
      not any("sudo umount" in c or "sudo -n umount" in c for c in every_tm_command)
      and any("diskutil unmount " + TM_MOUNT in c for c in every_tm_command),
      str(every_tm_command))
check("the wall report names the sudoers rule as what removes the wall unattended",
      any("config/sudoers-mount-apfs-readonly-for-backup-recovery" in l for l in wall_report.lines),
      str(wall_report.lines))

# --------------------------------------------------------------------------
# --prompt-for-root: off by default, and the only thing that drops sudo's -n
# --------------------------------------------------------------------------

COLD_THEN_PROMPTED = [
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (1, "", "sudo: a password is required\n")),
    # "sudo mount_apfs" is not a substring of "sudo -n mount_apfs", so this
    # entry answers the prompting form of the mount and only that form.
    ("sudo mount_apfs", (0, "", "")),
    ("diskutil unmount", (0, "", "")),
    TM_LAID_OUT,
    (TM_FIND, (0, TM_DATA_ROOT + "/Users/el/Projects/nedsnodes/a/b.md\n", "")),
]

tm_cold_default = FakeRunner(COLD_THEN_PROMPTED)
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_cold_default)
check("without --prompt-for-root a cold sudo stops at the wall, as an unattended run must",
      report.status == UNAVAILABLE
      and any("the mount was refused: sudo: a password is required" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... after actually TRYING the mount, which is the only thing that can see the sudoers rule",
      any("sudo -n mount_apfs" in c for c in tm_cold_default.calls),
      "`sudo -n true` fails with the rule installed too, so stopping on it makes the rule useless")
check("... and no sudo without -n is ever run, so an unattended run cannot hang on a prompt",
      not any(c.startswith("sudo ") and not c.startswith("sudo -n ") for c in tm_cold_default.calls),
      str(tm_cold_default.calls))

tm_cold_prompted = FakeRunner(COLD_THEN_PROMPTED)
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14",
                                    runner=tm_cold_prompted, prompt_for_root=True)
check("with --prompt-for-root a cold sudo is crossed and the snapshot is searched",
      report.status == FOUND
      and any("holds /Users/el/Projects/nedsnodes/a/b.md" in l for l in report.lines),
      "%s %s" % (report.status, report.lines))
check("... by running the mount itself, without -n, so sudo can ask at the terminal",
      any(c == "sudo mount_apfs -o ro -s com.apple.TimeMachine.2026-08-13-183101.backup "
               "/dev/disk5s2 " + TM_MOUNT for c in tm_cold_prompted.calls)
      and not any("sudo -n mount_apfs" in c for c in tm_cold_prompted.calls),
      str(tm_cold_prompted.calls))
check("... and the report says sudo was given the terminal, not that it was already warm",
      any("--prompt-for-root, which let sudo ask at the terminal" in l for l in report.lines)
      and not any("already-warm" in l for l in report.lines),
      str(report.lines))
check("... and what it mounted is still released with diskutil unmount",
      any(c == "diskutil unmount " + TM_MOUNT for c in tm_cold_prompted.calls),
      str(tm_cold_prompted.calls))

tm_warm_prompted = FakeRunner(WARM + [("sudo mount_apfs", (0, "", "")), (TM_FIND, (0, "", ""))])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14",
                                    runner=tm_warm_prompted, prompt_for_root=True)
check("with --prompt-for-root and a credential already cached, the search still runs",
      report.status == NOT_FOUND, "%s %s" % (report.status, report.lines))

code, text = run_main(["a/b.md", "--repo", "/repo", "--skip", "localsnapshots", "--skip", "git", "--skip", "reflog",
                       "--skip", "transcripts", "--skip", "box", "--prompt-for-root"],
                      FakeRunner(COLD_THEN_PROMPTED))
check("--prompt-for-root reaches the Time Machine surface from the command line",
      code == finder.EXIT_FOUND_COPY_COMMAND_PRINTED and "Recoverable from: time machine." in text,
      "exit=%s\n%s" % (code, text))
check("... and a Time Machine hit reached with --prompt-for-root sends its printed command to the user, "
      "since its sudo may ask for his password",
      "Nothing was copied yet: give the user the commands printed under time machine, in order, since their "
      "sudo may ask for his password. Each surface's commands copy a version into" in text
      and "yourself" not in text, text)

code, text = run_main(["a/b.md", "--repo", "/repo", "--skip", "localsnapshots", "--skip", "git", "--skip", "reflog",
                       "--skip", "transcripts", "--skip", "box"], FakeRunner(COLD_THEN_PROMPTED))
check("the flag is off by default: the identical run without it stops at the wall",
      code == 3 and "Could NOT search: time machine" in text, "exit=%s\n%s" % (code, text))

# --------------------------------------------------------------------------
# The run the sudoers rule exists for, and the failure it must not be confused with
# --------------------------------------------------------------------------

# Nobody at the keyboard, nothing cached, and the mount goes through anyway
# because the rule covers that one command. `sudo -n true` still FAILS here —
# NOPASSWD applies to the commands in the entry and `true` is not one of them —
# so a surface that stopped on that probe would report UNAVAILABLE for the very
# run the rule was written for.
RULE_INSTALLED = [
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (0, "", "")),
    ("diskutil unmount", (0, "", "")),
    TM_LAID_OUT,
    (TM_FIND, (0, TM_DATA_ROOT + "/Users/el/Projects/nedsnodes/a/b.md\n", "")),
]

tm_rule_installed = FakeRunner(RULE_INSTALLED)
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_rule_installed)
check("with the sudoers rule installed the surface is searched with nobody present",
      report.status == FOUND,
      "`sudo -n true` fails with the rule installed too; only trying the mount can tell")
check("... and no wall is declared, so nothing goes looking for the user",
      not any("this is a real wall" in l for l in report.lines), str(report.lines))
check("... and the report names the rule as what carried it, not a warm credential",
      any("the sudoers rule is installed" in l for l in report.lines)
      and not any("already-warm" in l for l in report.lines),
      str(report.lines))
check("... and since the rule lets its printed sudo mount run with no password, the agent runs it itself",
      report.prints_copy_command and not report.copy_command_may_ask_password
      and "run the commands printed under time machine yourself" in finder.render_summary([report]),
      finder.render_summary([report]))


class FirstCandidateBusyRunner(FakeRunner):
    """The 2026-08-13 candidate refuses with Resource busy; everything else answers the table.

    A surface that treated any cold mount failure as the password wall would
    stop here and send the user after a password that was never the problem.
    """

    def __call__(self, argv, timeout=None, cwd=None):
        joined = " ".join(argv)
        if "mount_apfs" in joined and "2026-08-13-183101" in joined:
            self.calls.append(joined)
            return (1, "", "mount_apfs: volume could not be mounted: Resource busy\n")
        return FakeRunner.__call__(self, argv, timeout, cwd)


tm_busy_then_mounts = FirstCandidateBusyRunner(RULE_INSTALLED)
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_busy_then_mounts)
check("a busy snapshot is one snapshot's problem, not a credential wall: the walk goes on",
      report.status == FOUND,
      "%s %s" % (report.status, report.lines))
check("... and the busy one is still reported, in mount_apfs's own words",
      any("could not search com.apple.TimeMachine.2026-08-13-183101.backup" in l and "Resource busy" in l
          for l in report.lines),
      str(report.lines))

tm_busy_then_walled = FirstCandidateBusyRunner([
    ("tmutil destinationinfo", DESTINATION_INFO),
    ("diskutil info", DISKUTIL_MOUNTED),
    ("diskutil apfs listSnapshots", SNAPSHOT_LIST),
    ("sudo -n true", (1, "", "sudo: a password is required\n")),
    ("sudo -n mount_apfs", (1, "", "sudo: a password is required\n")),
])
report = finder.search_time_machine("a/b.md", newest_date_held="2026-08-14", runner=tm_busy_then_walled)
check("a wall reached after another failure reports that earlier one too, rather than dropping it",
      any("this is a real wall" in l for l in report.lines)
      and any("Resource busy" in l for l in report.lines)
      and any("a password is required" in l for l in report.lines),
      str(report.lines))

check("sudo's non-interactive refusal is told apart from mount_apfs's own failures",
      finder._is_sudo_non_interactive_refusal("sudo: a password is required\n")
      and finder._is_sudo_non_interactive_refusal("sudo: sorry, a password is required to run sudo\n")
      and not finder._is_sudo_non_interactive_refusal(
          "mount_apfs: volume could not be mounted: Resource busy\n")
      and not finder._is_sudo_non_interactive_refusal(""))

# --------------------------------------------------------------------------
# A query written as it is cited (walk merge-lane-mac-helper-open-items-and-
# questions-2026-09-23, item 17): the scp form, ../ and ~ name the path they
# point at, and every other form keeps the meaning the usage block gives it.
# --------------------------------------------------------------------------

plain = finder._plain_path_from_cited_query
check("cited query: the scp form with a user and an absolute path is that path",
      plain("nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/x.md") == "/home/nedlern/nedsnodes-logs/walk/x.md")
check("cited query: a known host without a user is taken off too",
      plain("ned-box:/home/nedlern/x.md") == "/home/nedlern/x.md")
check("cited query: ~ after a known host is that host's home, not this machine's",
      plain("nedlern@ned-box:~/nedsnodes-logs/x.md") == "/home/nedlern/nedsnodes-logs/x.md"
      and plain("ned-box:~") == "/home/nedlern")
check("cited query: a relative path after a known host is inside that host's home",
      plain("nedlern@ned-box:nedsnodes-logs/x.md") == "/home/nedlern/nedsnodes-logs/x.md")
check("cited query: an unknown host keeps an absolute path and a bare name",
      plain("someone@elsewhere:/srv/x.md") == "/srv/x.md" and plain("someone@elsewhere:x.md") == "x.md")
try:
    plain("someone@elsewhere:docs/x.md")
    refusal = None
except finder.CitedQueryCannotBePlaced as error:
    refusal = str(error)
check("cited query: a relative path with directories after an unknown host is refused, naming the host",
      refusal == "Give the file's absolute path on elsewhere: this program does not know that host's home directory.",
      repr(refusal))
check("cited query: a colon with no user before it and no known host is part of the name",
      plain("notes:draft.md") == "notes:draft.md" and plain("docs/a:b.md") == "docs/a:b.md")
check("cited query: ../ and ./ are placed from the current directory",
      plain("../scripts/x.py", cwd="/r/docs") == "/r/scripts/x.py" and plain("./x.md", cwd="/r/docs") == "/r/docs/x.md")
check("cited query: a .. anywhere in a relative path is placed from the current directory too",
      plain("docs/../scripts/x.py", cwd="/r") == "/r/scripts/x.py")
check("cited query: a repo-relative path or a fragment keeps its meaning, whatever the current directory",
      plain("docs/x.md", cwd="/r/sub") == "docs/x.md" and plain("x.md", cwd="/r/sub") == "x.md")
check("cited query: a dotfile is a name, not a ./ path",
      plain(".env", cwd="/r/sub") == ".env" and plain(".claude/settings.json", cwd="/r/sub") == ".claude/settings.json")
check("cited query: an absolute path comes back as it is, and ~ is this machine's home",
      plain("/abs/x.md") == "/abs/x.md" and plain("~/x.md") == os.path.expanduser("~/x.md"))

usage_runner = FakeRunner([])
usage_errors = io.StringIO()
with contextlib.redirect_stderr(usage_errors):
    try:
        finder.main(["someone@elsewhere:docs/x.md"], runner=usage_runner)
        usage_exit = None
    except SystemExit as stop:
        usage_exit = stop.code
check("cited query: the command line refuses an unknown host's relative path with exit 2, searching nothing",
      usage_exit == 2 and "Give the file's absolute path on elsewhere" in usage_errors.getvalue()
      and usage_runner.calls == [],
      "exit=%s calls=%s\n%s" % (usage_exit, usage_runner.calls, usage_errors.getvalue()))

# A shell left standing in a removed worktree, which two transcripts show
# (the locator's PR 703 review 5307798976): a ../ query has nowhere to be placed from.
directory_before = os.getcwd()
gone_runner = FakeRunner([])
gone_errors = io.StringIO()
with tempfile.TemporaryDirectory() as tmp:
    removed = Path(tmp, "removed-worktree")
    removed.mkdir()
    os.chdir(str(removed))
    removed.rmdir()
    try:
        try:
            plain("../x.md")
            gone_refusal = None
        except finder.CitedQueryCannotBePlaced as error:
            gone_refusal = str(error)
        except Exception as error:  # reported as this case's failure, not a crash of the whole suite
            gone_refusal = "raised %r" % error
        with contextlib.redirect_stderr(gone_errors):
            try:
                finder.main(["../x.md", "--repo", str(tmp)], runner=gone_runner)
                gone_exit = None
            except SystemExit as stop:
                gone_exit = stop.code
            except Exception as error:
                gone_exit = "raised %r" % error
    finally:
        os.chdir(directory_before)
check("cited query: from a current directory that no longer exists, ../ is refused with what to give instead",
      gone_refusal == "Give the file's absolute path: the current directory no longer exists, so '../x.md' cannot "
                      "be placed from it.", repr(gone_refusal))
check("cited query: ... and the command line exits 2 with that instruction, searching nothing",
      gone_exit == 2 and "the current directory no longer exists" in gone_errors.getvalue() and gone_runner.calls == [],
      "exit=%s calls=%s\n%s" % (gone_exit, gone_runner.calls, gone_errors.getvalue()))

# The case measured on 2026-09-29: the walk minutes of
# merge-lane-mac-helper-open-items-and-questions-2026-09-23, cited in the scp
# form, read NOT FOUND, exit 1, from the path they sat at.
with tempfile.TemporaryDirectory() as tmp:
    store = Path(tmp, "nedsnodes-logs")
    minutes = Path(store, "walk", "some-walk-minutes.md")
    minutes.parent.mkdir(parents=True)
    minutes.write_text("the rulings\n")
    cited = "nedlern@ned-box:%s" % minutes
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        code = finder.main([cited, "--repo", str(tmp), "--log-store-root", str(store),
                            "--skip", "localsnapshots", "--skip", "git", "--skip", "reflog", "--skip", "transcripts",
                            "--skip", "box", "--skip", "timemachine"],
                           runner=RunsLocallyRefusesSsh([]))
    text = captured.getvalue()
copied_lines = [l.strip()[len("copied to "):] for l in text.splitlines() if l.strip().startswith("copied to ")]
check("cited query: a log-store file cited in the scp form is FOUND at its own path, exit 0, and copied",
      code == 0 and "log-store       FOUND" in text and "Recoverable from: log-store." in text
      and len(copied_lines) == 1 and Path(copied_lines[0]).read_text() == "the rulings\n"
      and "$ cp" not in text,
      "exit=%s\n%s" % (code, text))
check("cited query: ... and the summary says where the copy went, and that nothing was written anywhere else",
      any(l.startswith("Copied 1 version(s) into %s: open them there; nothing was written anywhere else"
                       % os.path.dirname(copied_lines[0] if copied_lines else "")) for l in text.splitlines()),
      text)
check("cited query: ... and the header shows the path searched and the form it was given in",
      "Searching every history the Mac and ned-box keep for: %s (given as %s)" % (minutes, cited) in text, text)

# A directory that became a symlink after the commit that held the file: git holds a/b.md, and a/ now leads
# to real-a/, so the search where the symlink leads finds nothing and the search as written must find it.
with tempfile.TemporaryDirectory() as tmp:
    repo = git_fixture_repo(tmp)
    Path(repo, "real-a").mkdir()
    Path(repo, "a").symlink_to("real-a")
    # A snapshot taken after the symlink follows it, so a snapshot surface given the spelling as written
    # offers the newer file as the older one; each must be asked for the spelling the symlink leads to only.
    searched_by = {}
    replaced = {}
    for name in ("search_local_snapshots", "search_log_store", "search_transcripts", "search_timeshift",
                 "search_time_machine"):
        replaced[name] = getattr(finder, name)

        def recorder(wanted, *args, _name=name, **kwargs):
            searched_by.setdefault(_name, []).append(wanted)
            return finder.SurfaceReport(_name, finder.NOT_FOUND, ["(recorded by the test)"])
        setattr(finder, name, recorder)
    os.chdir(str(repo))
    try:
        captured = io.StringIO()
        recorded = RunsLocallyRefusesSsh([])
        with contextlib.redirect_stdout(captured):
            code = finder.main(["./a/b.md", "--repo", "."], runner=recorded)
        text = captured.getvalue()
    finally:
        os.chdir(directory_before)
        for name, function in replaced.items():
            setattr(finder, name, function)
    git_lines = [l for l in text.splitlines() if l.startswith("git ") and not l.startswith("git reflog")]
    check("search through a directory that became a symlink: git is searched where the symlink leads, NOT "
          "FOUND, and then as written, FOUND, exit 0",
          code == 0 and len(git_lines) == 2 and "NOT FOUND" in git_lines[0] and "FOUND" in git_lines[1]
          and "NOT FOUND" not in git_lines[1]
          and "Searching every history the Mac and ned-box keep for: real-a/b.md (given as ./a/b.md)" in text
          and "Searching every history the Mac and ned-box keep for: a/b.md (given as ./a/b.md)" in text,
          "exit=%s\n%s" % (code, text))
    check("... and git reflog is searched under both spellings too",
          sum(1 for l in text.splitlines() if l.startswith("git reflog")) == 2, text)
    # Timeshift gets the full path too, to test in every snapshot; this run is not on ned-box, so it gets both.
    check("... and every other surface is searched once, where the symlink leads, never as written",
          sorted(searched_by) == sorted(replaced)
          and all(spellings == ([[os.path.join(os.path.realpath(str(repo)), "real-a", "b.md"), "real-a/b.md"]]
                                if name == "search_timeshift" else ["real-a/b.md"])
                  for name, spellings in searched_by.items()), repr(searched_by))
    check("... and the run's line says only git and the git reflog search the spelling as written",
          "./a/b.md runs through a symlink, so every history this run searches, meaning each backup or record of past versions, looks for real-a/b.md, where the "
          "symlink leads now, and git and the git reflog then also search a/b.md, the path as typed, without following its symlinks" in text, text)

with tempfile.TemporaryDirectory() as tmp:
    repo = git_fixture_repo(tmp)
    subdirectory = Path(repo, "sub")
    subdirectory.mkdir()
    code, out, _ = finder.run_command(["git", "-C", str(repo), "rev-parse", "--show-toplevel"])
    top_level = out.strip()
    for repo_argument in (".", str(repo)):
        os.chdir(str(subdirectory))
        try:
            captured = io.StringIO()
            recorded = RunsLocallyRefusesSsh([])
            with contextlib.redirect_stdout(captured):
                code = finder.main(["../a/b.md", "--repo", repo_argument,
                                    "--skip", "localsnapshots", "--skip", "reflog", "--skip", "logstore",
                                    "--skip", "transcripts", "--skip", "box", "--skip", "timemachine"],
                                   runner=recorded)
            text = captured.getvalue()
            shown = [l.strip()[len("copied to "):] for l in text.splitlines()
                     if l.strip().startswith("copied to ")]
            recovered = Path(shown[0]).read_text() if shown else ""
        finally:
            os.chdir(directory_before)
        check("cited query: ../a/b.md from a subdirectory, --repo %s, is searched as a/b.md and FOUND in git"
              % ("." if repo_argument == "." else "<top level>"),
              code == 0 and "Searching every history the Mac and ned-box keep for: a/b.md (given as ../a/b.md)" in text
              and "git             FOUND" in text,
              "exit=%s\n%s" % (code, text))
        check("cited query: ... and the copy this run made holds the file",
              shown and re.fullmatch(r"git-[0-9a-f]{8}-b(-\d+)?\.md", os.path.basename(shown[0]))
              and recovered == "v2\n", "%s -> %r" % (shown, recovered))
        git_log_calls = [c for c in recorded.calls if c.startswith("git -C ") and " log " in c]
        check("cited query: ... and every git log lookup runs at the repository's top level, not the subdirectory",
              git_log_calls and all(c.startswith("git -C %s log " % top_level) for c in git_log_calls),
              "\n".join(git_log_calls))
    check("cited query: the snapshot surface, handed the repo-relative form, tests the file inside the repository",
          finder._local_snapshot_probe_path("a/b.md", str(repo), finder.run_command)[0]
          == finder._below_data_volume(os.path.join(top_level, "a", "b.md")),
          str(finder._local_snapshot_probe_path("a/b.md", str(repo), finder.run_command)))

# A FOUND stands alone: when the copy at the wanted path is newer than every
# other name, nothing is listed beside it.
with tempfile.TemporaryDirectory() as tmp:
    store, (exact_copy, older_rename, newer_rename, unrelated) = log_store_fixture(tmp)
    newest = time.mktime(time.strptime("2026-09-25 12:00", "%Y-%m-%d %H:%M"))
    os.utime(str(exact_copy), (newest, newest))
    report = finder.search_log_store("docs/drafts/pr-main-process-design.md", str(store), "", RunsLocallyRefusesSsh([]))
    listed = [l.strip() for l in report.lines if l.startswith("    ")]
    older_lines = [l for l in report.lines if "older file(s)" in l]
    command = older_lines[0].split("list every name with: ", 1)[-1] if older_lines else ""
    command = command[:-1] if command.endswith(")") else command
    listed_by_command = subprocess.run(["sh", "-c", command], capture_output=True, text=True)
    check("log-store: a copy at the wanted path newer than every candidate stands alone, the only file listed",
          report.status == FOUND and [l.split("  ", 1)[1] for l in listed] == [str(exact_copy)]
          and not any(l.startswith("Candidates only") for l in report.lines)
          and version_sources(report) == [("file", str(exact_copy))],
          str(report.lines))
    check("log-store: ... and the older candidates are one line, a count and a command that lists every name",
          older_lines == ["(2 older file(s) with 'pr-main-process-design' in their name are candidates only and not"
                          " listed; list every name with: %s)" % command]
          and listed_by_command.returncode == 0 and len(listed_by_command.stdout.splitlines()) == 3,
          "%s -> exit %s\n%s" % (older_lines, listed_by_command.returncode, listed_by_command.stdout))

# --------------------------------------------------------------------------
# A searched name that starts with "-", or holds a quote or regex characters,
# reaches every transcripts grep as text, and the printed recovery command
# runs and matches it literally.
# --------------------------------------------------------------------------

DASH_NAME = "-notes.md"
QUOTE_AND_REGEX_NAME = "ned's.v2[1].md"


def run_recovery_command(command, path_entry=None):
    environment = dict(os.environ)
    if path_entry:
        environment["PATH"] = "%s%s%s" % (path_entry, os.pathsep, environment["PATH"])
    return subprocess.run(["sh", "-c", command], capture_output=True, text=True, env=environment, timeout=30)


with tempfile.TemporaryDirectory() as tmp:
    mac_dir = Path(tmp, "mac-transcripts", "p")
    mac_dir.mkdir(parents=True)
    session = Path(mac_dir, "session.jsonl")
    # Each decoy is matched by the name read as a regex but not by the name read literally:
    # "." matches any character and "[1]" matches "1".
    session.write_text('{"text": "decoy ned\'sXv21Xmd and -notesXmd"}\n'
                       '{"text": "wrote -notes.md here"}\n'
                       '{"text": "and ned\'s.v2[1].md there"}\n')

    for name in (DASH_NAME, QUOTE_AND_REGEX_NAME):
        report = finder.search_transcripts(name, str(mac_dir.parent), "", finder.run_command)
        check("transcripts: the name %r is searched as text on this machine, and FOUND" % name,
              report.status == FOUND and ("    " + str(session)) in report.lines,
              "%s %s" % (report.status, report.lines))
        command = report.recovery[0] if report.recovery else ""
        printed = run_recovery_command(command)
        matched = printed.stdout.splitlines()
        check("transcripts: the printed recovery command for %r runs and prints only the lines that hold the "
              "name literally" % name,
              printed.returncode == 0 and printed.stderr == "" and matched
              and all(name in line for line in matched) and not any("decoy" in line for line in matched),
              "%r -> exit %s\n%s%s" % (command, printed.returncode, printed.stdout, printed.stderr))

    long_line_session = Path(mac_dir, "long-line-session.jsonl")
    long_line_session.write_text('{"text": "%s -notes.md %s"}\n' % ("x" * 3000000, "y" * 3000000))
    command = finder._transcript_context_print_command(DASH_NAME, str(long_line_session)) + " | head"
    started = time.monotonic()
    try:
        printed = run_recovery_command(command)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
    elapsed = time.monotonic() - started
    check("transcripts: the printed recovery command finishes on a transcript line 6 MB long and prints the "
          "context window around the name",
          not timed_out and elapsed < 20 and printed.returncode == 0
          and [len(line) for line in printed.stdout.splitlines()] == [400 + len(DASH_NAME) + 2000],
          "timed_out=%s elapsed=%.1fs" % (timed_out, elapsed))
    long_line_session.unlink()

    fake_bin = Path(tmp, "fake-bin")
    fake_bin.mkdir()
    fake_ssh = Path(fake_bin, "ssh")
    # Runs the remote command here, the way the remote shell would.
    fake_ssh.write_text('#!/bin/sh\nfor argument; do last=$argument; done\nexec sh -c "$last"\n')
    fake_ssh.chmod(0o755)
    for name in (DASH_NAME, QUOTE_AND_REGEX_NAME):
        box_hit_table = FakeRunner([("ssh", (0, "%s\n" % session, ""))])
        report = finder.search_transcripts(name, "/nonexistent-dir", "nedlern@ned-box", box_hit_table)
        command = report.recovery[0] if report.recovery else ""
        printed = run_recovery_command(command, path_entry=fake_bin)
        matched = printed.stdout.splitlines()
        check("transcripts: the printed ssh recovery command for %r survives both quoting layers and prints only "
              "the lines that hold the name literally" % name,
              command.startswith("ssh nedlern@ned-box ") and printed.returncode == 0 and printed.stderr == ""
              and matched
              and all(name in line for line in matched) and not any("decoy" in line for line in matched),
              "%r -> exit %s\n%s%s" % (command, printed.returncode, printed.stdout, printed.stderr))

    box_home = Path(tmp, "box-home")
    box_projects = Path(box_home, ".claude", "projects", "p")
    box_projects.mkdir(parents=True)
    Path(box_projects, "box-session.jsonl").write_text('{"text": "the box wrote -notes.md"}\n')
    box_runner = LocalShellRunner([], box_home)
    report = finder.search_transcripts(DASH_NAME, "/nonexistent-dir", "nedlern@ned-box", box_runner)
    check("transcripts: the box's grep script searches %r as text, and FINDS it" % DASH_NAME,
          any(l.startswith("ned-box (") and "1 session transcript(s) mention it" in l for l in report.lines),
          str(report.lines))

    store = Path(tmp, "store")
    copy_session = Path(store, "agent-session-files-by-machine", "mac", "projects", "-Users-el-x", "copy-session.jsonl")
    copy_session.parent.mkdir(parents=True)
    copy_session.write_text('{"text": "the Mac wrote -notes.md"}\n')
    on_box = RunsBashAndGrepHere([], box_home)
    reports = run_as_if_on(True, DASH_NAME, box_home, on_box, skip=ONLY_TRANSCRIPTS, log_store_root=str(store))
    check("transcripts: on the box, the log-store copy of the Mac's transcripts is searched for %r as text, and "
          "FOUND" % DASH_NAME,
          "the Mac, from its log-store copy: 1 session transcript(s) mention it" in reports[0].lines,
          str(reports[0].lines))

# --------------------------------------------------------------------------
# the found-copies folder: what is written, where, and what a failure says
# --------------------------------------------------------------------------

with tempfile.TemporaryDirectory() as tmp:
    folder = finder.FoundCopiesFolder(root=tmp, now=1792000000)
    check("found copies: the folder is <root>/<UTC time of the search to the second>",
          folder.path == os.path.join(tmp, "2026-10-14T174640Z"), folder.path)
    check("found copies: a name holding '/' or '..' stays inside the folder",
          os.path.dirname(folder.destination("../../etc/passwd")) == folder.path
          and os.path.dirname(folder.destination("a/b/../c.md")) == folder.path
          and folder.destination("..") == os.path.join(folder.path, "copy"),
          "%s %s %s" % (folder.destination("../../etc/passwd"), folder.destination("a/b/../c.md"),
                        folder.destination("..")))

    missing = finder.SurfaceReport("log-store", FOUND, [], versions=[
        finder.FoundVersion("logstore-x-gone.md", "file", str(Path(tmp, "gone.md")))])
    finder.copy_found_versions(missing, folder=folder)
    check("found copies: a version that cannot be read is a 'could NOT copy' line naming it, and nothing is written",
          missing.copied == [] and len(missing.copy_failures) == 1
          and any(l.startswith("could NOT copy %s — " % Path(tmp, "gone.md")) and "No such file" in l
                  for l in missing.lines)
          and not os.path.exists(folder.path),
          "%s %s" % (missing.lines, os.path.exists(folder.path)))

    source = Path(tmp, "kept.md")
    source.write_text("kept\n")
    blocked_root = Path(tmp, "not-a-directory")
    blocked_root.write_text("a file where the folder's root would go\n")
    blocked = finder.FoundCopiesFolder(root=str(blocked_root), now=1792000000)
    unwritable = finder.SurfaceReport("log-store", FOUND, [], versions=[
        finder.FoundVersion("logstore-x-kept.md", "file", str(source))])
    finder.copy_found_versions(unwritable, folder=blocked)
    check("found copies: a folder that cannot be made is a 'could NOT copy' line saying where it could not write",
          unwritable.copied == [] and len(unwritable.copy_failures) == 1
          and any(l.startswith("could NOT copy %s — could not write into %s" % (source, blocked.path))
                  for l in unwritable.lines),
          str(unwritable.lines))

    two = finder.SurfaceReport("git", FOUND, [], versions=[
        finder.FoundVersion("git-aaaaaaaa-x.md", "git", "aaaa:x.md", repo=tmp),
        finder.FoundVersion("logstore-x-kept.md", "file", str(source))])
    finder.copy_found_versions(two, folder=folder, fetch=lambda argv: (128, b"", "fatal: bad object aaaa\n"))
    check("found copies: one failed version does not stop the next from being copied, and the exit is still 0",
          len(two.copied) == 1 and Path(two.copied[0]).read_text() == "kept\n" and len(two.copy_failures) == 1
          and any(l == "could NOT copy aaaa:x.md in %s — git exited 128: fatal: bad object aaaa" % tmp
                  for l in two.lines)
          and finder.exit_status([two]) == finder.EXIT_FOUND,
          "%s %s" % (two.lines, finder.exit_status([two])))
    check("found copies: a successful copy leaves no hidden partial file beside it",
          not [n for n in os.listdir(folder.path) if n.startswith(".partial-")], str(os.listdir(folder.path)))

    printed_only = finder.SurfaceReport("time machine", FOUND, [], ["mkdir -p x && cp -n a b"],
                                        prints_copy_command=True)
    check("found copies: a hit reached only through a printed copy command exits 5, not 0: nothing was copied",
          finder.exit_status([printed_only]) == finder.EXIT_FOUND_COPY_COMMAND_PRINTED,
          str(finder.exit_status([printed_only])))

    transcript_only = finder.SurfaceReport("transcripts", FOUND, ["x.md typed in session s"],
                                           ["grep -n x.md session.jsonl | head"])
    check("found copies: a hit that is only a transcript exits 4, since its context print copies nothing",
          finder.exit_status([transcript_only]) == finder.EXIT_FOUND_BUT_NOT_COPIED
          and "No version was copied" in finder.render_summary([transcript_only]),
          "%s\n%s" % (finder.exit_status([transcript_only]), finder.render_summary([transcript_only])))

    release_only = finder.SurfaceReport("local snapshots", FOUND, [], ["diskutil unmount /tmp/m"], versions=[
        finder.FoundVersion("localsnapshot-x-gone.md", "file", str(Path(tmp, "no-such-file")))])
    finder.copy_found_versions(release_only, folder=folder)
    check("found copies: a snapshot read in place whose copy failed, leaving only the unmount, exits 4, not 0",
          release_only.copied == [] and finder.exit_status([release_only]) == finder.EXIT_FOUND_BUT_NOT_COPIED,
          "%s %s" % (release_only.lines, finder.exit_status([release_only])))

    failed_git = finder.SurfaceReport("git", FOUND, [], versions=[
        finder.FoundVersion("git-bbbbbbbb-x.md", "git", "bbbb:x.md", repo=tmp)])
    finder.copy_found_versions(failed_git, folder=folder, fetch=lambda argv: (128, b"", "fatal: bad object\n"))
    check("found copies: a transcript next to a failed git copy exits 4, not 0",
          finder.exit_status([transcript_only, failed_git]) == finder.EXIT_FOUND_BUT_NOT_COPIED,
          str(finder.exit_status([transcript_only, failed_git])))
    check("found copies: ... while one copied version anywhere makes the run exit 0",
          finder.exit_status([transcript_only, failed_git, two]) == finder.EXIT_FOUND,
          str(finder.exit_status([transcript_only, failed_git, two])))

    real_fdopen = os.fdopen

    class WritesHalfThenFails:
        def __init__(self, fd, mode):
            self.handle = real_fdopen(fd, mode)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()
            return False

        def write(self, content):
            self.handle.write(content[:3])
            self.handle.flush()
            raise OSError(28, "No space left on device")

    half_folder = finder.FoundCopiesFolder(root=str(Path(tmp, "half-root")), now=1792000100)
    half = finder.SurfaceReport("log-store", FOUND, [], versions=[
        finder.FoundVersion("logstore-x-kept.md", "file", str(source))])
    finder.os.fdopen = WritesHalfThenFails
    try:
        finder.copy_found_versions(half, folder=half_folder)
    finally:
        finder.os.fdopen = real_fdopen
    left_behind = sorted(os.listdir(half_folder.path)) if os.path.isdir(half_folder.path) else []
    check("found copies: a write that fails partway leaves no file in the folder, and its line says so",
          half.copied == [] and left_behind == []
          and any("No space left on device; no partial file was left" in l for l in half.lines),
          "%s %s" % (left_behind, half.lines))

    stuck_folder = finder.FoundCopiesFolder(root=str(Path(tmp, "stuck-root")), now=1792000200)
    stuck = finder.SurfaceReport("log-store", FOUND, [], versions=[
        finder.FoundVersion("logstore-x-kept.md", "file", str(source))])
    real_unlink = finder.os.unlink

    def unlink_refused(path, *args, **kwargs):
        raise PermissionError(13, "Permission denied", path)
    finder.os.fdopen = WritesHalfThenFails
    finder.os.unlink = unlink_refused
    try:
        finder.copy_found_versions(stuck, folder=stuck_folder)
    finally:
        finder.os.fdopen = real_fdopen
        finder.os.unlink = real_unlink
    stuck_left = sorted(os.listdir(stuck_folder.path))
    check("found copies: a partial file that cannot be removed is named on the line, never under a copy's name",
          stuck.copied == [] and len(stuck_left) == 1 and stuck_left[0].startswith(".partial-")
          and any("a partial file was left at %s and is not a copy" % os.path.join(stuck_folder.path, stuck_left[0])
                  in l for l in stuck.lines),
          "%s %s" % (stuck_left, stuck.lines))

    linked_folder = finder.FoundCopiesFolder(root=str(Path(tmp, "linked-root")), now=1792000300)
    linked = finder.SurfaceReport("log-store", FOUND, [], versions=[
        finder.FoundVersion("logstore-x-kept.md", "file", str(source))])
    finder.os.unlink = unlink_refused
    try:
        finder.copy_found_versions(linked, folder=linked_folder)
    finally:
        finder.os.unlink = real_unlink
    linked_left = sorted(n for n in os.listdir(linked_folder.path) if n.startswith(".partial-"))
    check("found copies: a temporary link that cannot be removed after a copy is named on the copy's line",
          len(linked.copied) == 1 and len(linked_left) == 1
          and any(l.startswith("copied to %s; a hidden second link to it, %s, could not be removed"
                               % (linked.copied[0], os.path.join(linked_folder.path, linked_left[0])))
                  for l in linked.lines),
          "%s %s" % (linked_left, linked.lines))

    refused_folder = finder.FoundCopiesFolder(root=str(Path(tmp, "refused-root")), now=1792000400)
    refused = finder.SurfaceReport("log-store", FOUND, [], versions=[
        finder.FoundVersion("logstore-x-kept.md", "file", str(source))])
    real_link = finder.os.link

    def link_refused(source_path, target_path, *args, **kwargs):
        raise OSError(1, "Operation not permitted")
    finder.os.link = link_refused
    try:
        finder.copy_found_versions(refused, folder=refused_folder)
    finally:
        finder.os.link = real_link
    check("found copies: a link that fails is a could NOT copy line, and the temporary file is removed",
          refused.copied == [] and os.listdir(refused_folder.path) == []
          and any(l.startswith("could NOT copy ") and "Operation not permitted; no partial file was left" in l
                  for l in refused.lines),
          "%s %s" % (os.listdir(refused_folder.path), refused.lines))

code, out, err = finder.fetch_bytes(["definitely-not-a-command-on-this-machine"])
check("found copies: a fetch whose program is absent reports exit 127 and says so, instead of raising",
      code == 127 and out == b"" and "not found on this machine" in err, "%s %r %r" % (code, out, err))
code, out, err = finder.fetch_bytes(["sleep", "5"], timeout=0.2)
check("found copies: a fetch that runs past its time limit reports exit 124, instead of raising",
      code == 124 and "timed out after" in err, "%s %r" % (code, err))


# -- a git blob id: git first, then the guarded-file hook's log and the first snapshot after it

def blob_seen_line(seen, blob_id):
    body = "\t".join(["seen", str(seen), "session", "owner", blob_id, blob_id, ""])
    return "%s\t%s\n" % (body, "0" * 16)


def local_nanoseconds(stamp):
    return int(time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M:%S")) * 1e9)


class RunsBashGitAndGrepHere(RunsBashAndGrepHere):
    """RunsBashAndGrepHere that runs git for real too."""

    def __call__(self, argv, timeout=None, cwd=None):
        if argv[0] == "git":
            self.calls.append(" ".join(argv))
            return finder.run_command(argv, timeout=timeout or finder.SHORT_TIMEOUT_SECONDS)
        return RunsBashAndGrepHere.__call__(self, argv, timeout, cwd)


check("blob id: 40 lowercase hexadecimal characters are a git blob id",
      finder.is_git_blob_id("0123456789abcdef0123456789abcdef01234567"))
check("blob id: 39 characters, capitals, or a path are not",
      not any(finder.is_git_blob_id(query) for query in (
          "0123456789abcdef0123456789abcdef0123456", "0123456789ABCDEF0123456789ABCDEF01234567",
          "docs/0123456789abcdef0123456789abcdef01234567")))

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp).resolve()
    repo = tmp / "repo"
    repo.mkdir()
    git_clean("init", "-q", cwd=repo)
    (repo / "CLAUDE.md").write_text("committed\n")
    git_clean("add", "CLAUDE.md", cwd=repo)
    git_clean("commit", "-q", "-m", "add CLAUDE.md", cwd=repo)
    committed = finder.git_blob_id_of(b"committed\n")
    (repo / "CLAUDE.md").write_text("only staged\n")
    git_clean("add", "CLAUDE.md", cwd=repo)
    staged = finder.git_blob_id_of(b"only staged\n")
    absent = finder.git_blob_id_of(b"never in git\n")

    log_store = tmp / "log-store"
    path = "/home/nedlern/agents/seat/CLAUDE.md"
    seen = local_nanoseconds("2026-10-15 12:21:12")
    path_directory = log_store / "guarded-file-versions-and-approvals" / "ned-box" / path.lstrip("/")
    path_directory.mkdir(parents=True)
    (path_directory / "log").write_text(blob_seen_line(seen, absent) + blob_seen_line(seen + 10 ** 9, absent)
                                        + blob_seen_line(seen, staged))
    mac_directory = log_store / "guarded-file-versions-and-approvals" / "mac" / "Users/el/x/CLAUDE.md"
    mac_directory.mkdir(parents=True)
    (mac_directory / "log").write_text(blob_seen_line(seen, absent))
    snapshots = tmp / "snapshots"
    for name, text in (("2026-10-15_12-00-00", "never in git\n"), ("2026-10-15_13-00-00", "never in git\n"),
                       ("2026-10-15_14-00-00", "later\n")):
        (snapshots / name / "localhost" / path.lstrip("/")).parent.mkdir(parents=True)
        (snapshots / name / "localhost" / path.lstrip("/")).write_text(text)
    runner = RunsBashGitAndGrepHere([], tmp)

    report = finder.search_git_for_blob(committed, str(repo), runner)
    check("blob id: a blob a commit holds is FOUND in git, with the commit and the path, and copied",
          report.status == FOUND and report.commit_holds and any("CLAUDE.md, added or removed by" in l
                                                                 for l in report.lines)
          and report.versions[0].source == committed, "%s %s" % (report.status, report.lines))
    reports = finder.build_blob_report(committed, str(repo), "", str(snapshots), runner=runner,
                                       log_store_root=str(log_store), on_ned_box=True)
    check("blob id: when a commit holds it, nothing else is searched and the copy is the blob",
          [r.surface for r in reports] == ["git"] and len(reports[0].copied) == 1
          and Path(reports[0].copied[0]).read_bytes() == b"committed\n", "%s" % [r.render() for r in reports])

    report = finder.search_git_for_blob(staged, str(repo), runner)
    check("blob id: a blob git holds outside every commit is FOUND, and says no commit holds it",
          report.status == FOUND and not report.commit_holds
          and any("no commit and no reflog entry holds it" in l for l in report.lines), "%s" % report.lines)
    reports = finder.build_blob_report(staged, str(repo), "", str(snapshots), runner=runner,
                                       log_store_root=str(log_store), on_ned_box=True)
    check("blob id: and the hook's log and Timeshift are searched after it",
          [r.surface for r in reports] == ["git", "guarded-file log", "timeshift"], "%s" % [r.surface for r in reports])

    commit_id = git_clean("rev-parse", "HEAD", cwd=repo).strip()
    report = finder.search_git_for_blob(commit_id, str(repo), runner)
    check("blob id: a commit's id is NOT FOUND in git, saying it is a commit, not a file's content",
          report.status == NOT_FOUND and not report.commit_holds
          and any("is a commit, not a file's content" in l for l in report.lines), "%s %s" % (report.status, report.lines))
    report = finder.search_git_for_blob(absent, str(repo), FakeRunner([("cat-file -e", (0, "", "")),
                                                                       ("cat-file -t", (128, "", "fatal: injected"))]))
    check("blob id: a type lookup that fails is UNAVAILABLE in git",
          report.status == UNAVAILABLE and any("injected" in l for l in report.lines), "%s" % report.lines)

    report = finder.search_git_for_blob(absent, str(repo), runner)
    check("blob id: a blob git does not hold is NOT FOUND in git", report.status == NOT_FOUND
          and not report.commit_holds, "%s %s" % (report.status, report.lines))

    report = finder.search_guarded_file_versions_log(absent, str(log_store), "", runner)
    check("blob id: the hook's log gives each path and machine that saw it, with the first time, earliest first",
          report.sightings == [("mac", "/Users/el/x/CLAUDE.md", seen), ("ned-box", path, seen)]
          or report.sightings == [("ned-box", path, seen), ("mac", "/Users/el/x/CLAUDE.md", seen)],
          "%s" % report.sightings)
    check("blob id: with no copy in the store, the log surface is NOT FOUND and says so",
          report.status == NOT_FOUND and "the store keeps no copy of it" in report.lines
          and any("first at 2026-10-15 12:21:12" in l for l in report.lines), "%s" % report.lines)
    (path_directory / absent).write_text("never in git\n")
    report = finder.copy_found_versions(finder.search_guarded_file_versions_log(absent, str(log_store), "", runner))
    check("blob id: a copy the store keeps is FOUND and copied",
          report.status == FOUND and len(report.copied) == 1
          and Path(report.copied[0]).read_bytes() == b"never in git\n", "%s" % report.lines)
    (path_directory / absent).unlink()
    report = finder.search_guarded_file_versions_log(finder.git_blob_id_of(b"unseen\n"), str(log_store), "", runner)
    check("blob id: a blob no log line names is NOT FOUND, and there is no time for a snapshot",
          report.status == NOT_FOUND and report.sightings == []
          and any("no seen line" in l for l in report.lines), "%s" % report.lines)
    failing = FakeRunner([("bash", (2, "", "grep: injected failure"))])
    report = finder.search_guarded_file_versions_log(absent, str(log_store), "", failing)
    check("blob id: a log search that fails is UNAVAILABLE, with grep's words",
          report.status == UNAVAILABLE and any("injected failure" in l for l in report.lines), "%s" % report.lines)
    # The inner grep reads each log file the outer one listed; its failure is the search's, not "no line".
    stand_in_bin = tmp / "grep-fails-on-one-file"
    stand_in_bin.mkdir()
    (stand_in_bin / "grep").write_text(
        '#!/bin/sh\nif [ "$1" = "-F" ]; then echo "grep: injected read failure" >&2; exit 2; fi\n'
        'exec %s "$@"\n' % shlex.quote(shutil.which("grep")))
    (stand_in_bin / "grep").chmod(0o755)
    path_before = os.environ["PATH"]
    os.environ["PATH"] = "%s%s%s" % (stand_in_bin, os.pathsep, path_before)
    try:
        report = finder.search_guarded_file_versions_log(absent, str(log_store), "", runner)
    finally:
        os.environ["PATH"] = path_before
    check("blob id: a log file the inner grep cannot read makes the log surface UNAVAILABLE, with grep's words",
          report.status == UNAVAILABLE and any("exited 2" in l and "injected read failure" in l
                                               for l in report.lines), "%s %s" % (report.status, report.lines))
    unreadable = log_store / "guarded-file-versions-and-approvals" / "ned-box" / "home"
    unreadable.chmod(0)
    try:
        report = finder.search_guarded_file_versions_log(absent, str(log_store), "", runner)
    finally:
        unreadable.chmod(0o700)
    check("blob id: a log directory grep cannot read makes the log surface UNAVAILABLE",
          report.status == UNAVAILABLE and any("exited 2" in l for l in report.lines), "%s" % report.lines)
    report = finder.search_guarded_file_versions_log(absent, str(tmp / "no-log-store"), "", runner,
                                                     store_is_here=True)
    check("blob id: a log-store without the hook's directory is UNAVAILABLE",
          report.status == UNAVAILABLE and any("does not exist" in l for l in report.lines), "%s" % report.lines)

    report = finder.copy_found_versions(finder.search_timeshift_after(absent, path, seen, "", str(snapshots), runner,
                                                                      on_ned_box=True))
    check("blob id: the first Timeshift snapshot after the time the hook saw it is opened, and kept when its id matches",
          report.status == FOUND and any("is 2026-10-15_13-00-00" in l for l in report.lines)
          and Path(report.copied[0]).read_bytes() == b"never in git\n", "%s" % report.lines)
    report = finder.search_timeshift_after(finder.git_blob_id_of(b"other\n"), path, seen, "", str(snapshots), runner,
                                           on_ned_box=True)
    check("blob id: a snapshot holding another version is NOT FOUND, naming that version's id",
          report.status == NOT_FOUND and any(finder.git_blob_id_of(b"never in git\n") in l for l in report.lines),
          "%s" % report.lines)
    report = finder.search_timeshift_after(absent, "/home/nedlern/elsewhere.md", seen, "", str(snapshots), runner,
                                           on_ned_box=True)
    check("blob id: a snapshot without the path is NOT FOUND", report.status == NOT_FOUND
          and any("does not hold" in l for l in report.lines), "%s" % report.lines)
    report = finder.search_timeshift_after(absent, path, local_nanoseconds("2026-10-15 15:00:00"), "",
                                           str(snapshots), runner, on_ned_box=True)
    check("blob id: no snapshot after the time is NOT FOUND, and says so", report.status == NOT_FOUND
          and any("no snapshot" in l for l in report.lines), "%s" % report.lines)
    report = finder.search_timeshift_after(absent, path, seen, "", str(tmp / "no-snapshots"), runner, on_ned_box=True)
    check("blob id: a missing Timeshift root is UNAVAILABLE", report.status == UNAVAILABLE, "%s" % report.lines)
    report = finder.search_timeshift_after(absent, path, seen, "", str(snapshots),
                                           FakeRunner([("bash", (2, "", "ls: injected failure"))]), on_ned_box=True)
    check("blob id: a snapshot listing that fails is UNAVAILABLE", report.status == UNAVAILABLE
          and any("injected failure" in l for l in report.lines), "%s" % report.lines)
    held_file = snapshots / "2026-10-15_13-00-00" / "localhost" / path.lstrip("/")
    held_file.chmod(0)
    try:
        report = finder.search_timeshift_after(absent, path, seen, "", str(snapshots), runner, on_ned_box=True)
    finally:
        held_file.chmod(0o600)
    check("blob id: a snapshot file that cannot be read is UNAVAILABLE, not NOT FOUND",
          report.status == UNAVAILABLE and any("could not be read" in l for l in report.lines), "%s" % report.lines)
    held_directory = held_file.parent
    held_directory.chmod(0o600)
    try:
        report = finder.search_timeshift_after(absent, path, seen, "", str(snapshots), runner, on_ned_box=True)
    finally:
        held_directory.chmod(0o700)
    check("blob id: a snapshot directory that cannot be searched is UNAVAILABLE, not NOT FOUND",
          report.status == UNAVAILABLE and any("Permission denied" in l for l in report.lines), "%s" % report.lines)
    report = finder.search_timeshift_after(absent, path + "/below", seen, "", str(snapshots), runner, on_ned_box=True)
    check("blob id: a path under a file is missing, not unreadable",
          report.status == NOT_FOUND and any("does not hold" in l for l in report.lines), "%s" % report.lines)
    resolver_fails = FakeRunner([("ls -1", (0, "2026-10-15_13-00-00\n", "")), ("python3 -c", (1, "", "injected"))])
    report = finder.search_timeshift_after(absent, path, seen, "", str(snapshots), resolver_fails, on_ned_box=True)
    check("blob id: a resolver that fails is UNAVAILABLE, with its words, not NOT FOUND",
          report.status == UNAVAILABLE and any("injected" in l for l in report.lines), "%s" % report.lines)

    report = finder.search_git_for_blob(absent, str(repo), FakeRunner([("cat-file -e", (128, "", "fatal: injected"))]))
    check("blob id: git that fails is UNAVAILABLE in git, not NOT FOUND",
          report.status == UNAVAILABLE and not report.commit_holds, "%s %s" % (report.status, report.lines))
    report = finder.search_git_for_blob(committed, str(repo), FakeRunner([("cat-file -e", (0, "", "")),
                                                                          ("cat-file -t", (0, "blob\n", "")),
                                                                          ("--find-object", (128, "", "fatal: injected"))]))
    check("blob id: a git log that fails after git holds the blob still copies it, and does not stop the search",
          report.status == FOUND and not report.commit_holds and any("not known" in l for l in report.lines),
          "%s" % report.lines)

    tm_table = [("tmutil destinationinfo", (0, "Name : Backup\n", "")),
                ("diskutil info", (0, "Device Node: /dev/disk5s2\nMount Point: /Volumes/Backup\n", "")),
                ("listSnapshots", (0, "Name: com.apple.TimeMachine.2026-10-15-140000.backup\n"
                                      "Name: com.apple.TimeMachine.2026-10-15-130000.backup\n"
                                      "Name: com.apple.TimeMachine.2026-10-15-120000.backup\n", "")),
                ("diskutil unmount", (0, "", "")), ("mkdir -p", (0, "", "")), ("mount_apfs", (0, "", "")),
                ("test -d", (0, "", "")), ("test -e", (0, "", ""))]
    tm = FakeRunner(tm_table)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen, tm)
    check("blob id: the first Time Machine snapshot after the time is opened, and its copy command printed",
          report.status == FOUND and any("2026-10-15-130000" in l for l in report.lines)
          and report.prints_copy_command and any("git hash-object" in l for l in report.lines)
          and any("2026-10-15-130000" in c for c in report.recovery), "%s %s" % (report.lines, report.recovery))
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen,
                                              FakeRunner([("mount_apfs", (1, "", "sudo: a password is required"))]
                                                         + tm_table))
    check("blob id: a Time Machine mount refused for want of a password is UNAVAILABLE, with the command printed",
          report.status == UNAVAILABLE and report.prints_copy_command, "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen,
                                              FakeRunner([("test -e", (1, "", ""))] + tm_table))
    check("blob id: a Time Machine snapshot without the path is NOT FOUND", report.status == NOT_FOUND,
          "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen, FakeRunner(
        [("tmutil destinationinfo", (127, "", "tmutil: not found on this machine"))]))
    check("blob id: with no Time Machine destination, as on ned-box, it is UNAVAILABLE and says to run on the Mac",
          report.status == UNAVAILABLE and report.lines == [
              "tmutil: not found on this machine, and Time Machine exists only on macOS, so this machine has no "
              "Time Machine backup to search; the version was seen on the Mac, so run this program there"],
          "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen, FakeRunner(
        [("tmutil destinationinfo", (1, "", "tmutil: injected failure"))]))
    check("blob id: a failed tmutil destinationinfo is UNAVAILABLE with tmutil's words, not 'no destination'",
          report.status == UNAVAILABLE
          and report.lines == ["tmutil destinationinfo exited 1 — tmutil: injected failure"], "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen, FakeRunner(
        [("diskutil info", (1, "", "Could not find disk: Backup"))] + tm_table))
    check("blob id: a failed diskutil info is UNAVAILABLE with diskutil's words, not 'not mounted', and offers no "
          "mount command",
          report.status == UNAVAILABLE and report.recovery == []
          and report.lines == ["the backup disk 'Backup' could not be looked up — diskutil info Backup exited 1 — "
                               "Could not find disk: Backup"], "%s %s" % (report.lines, report.recovery))
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen,
                                              FakeRunner([("test -e", (124, "", "timed out"))] + tm_table))
    check("blob id: a Time Machine snapshot whose test -e fails with an exit other than 1 is UNAVAILABLE, not NOT FOUND",
          report.status == UNAVAILABLE and any("exited 124 — timed out" in l for l in report.lines),
          "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen,
                                              FakeRunner([("diskutil info", (0, "Device Node: /dev/disk5s2\n", ""))]
                                                         + tm_table))
    check("blob id: a Time Machine disk that is not mounted is UNAVAILABLE, with the mount command",
          report.status == UNAVAILABLE and report.recovery == ["diskutil mount Backup"], "%s" % report.recovery)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", local_nanoseconds("2026-10-15 15:00:00"),
                                              tm)
    check("blob id: no Time Machine snapshot after the time is NOT FOUND", report.status == NOT_FOUND,
          "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen,
                                              FakeRunner([("listSnapshots", (1, "", "diskutil: injected failure"))]
                                                         + tm_table))
    check("blob id: a Time Machine snapshot listing that fails is UNAVAILABLE, with diskutil's words, not NOT FOUND",
          report.status == UNAVAILABLE and any("injected failure" in l for l in report.lines), "%s" % report.lines)
    report = finder.search_time_machine_after(absent, "/Users/el/x/CLAUDE.md", seen,
                                              FakeRunner([("diskutil info", (0, "Mount Point: /Volumes/Backup\n", ""))]
                                                         + tm_table))
    check("blob id: a Time Machine disk whose device node is not known is UNAVAILABLE, not NOT FOUND",
          report.status == UNAVAILABLE and any("device node is not known" in l for l in report.lines),
          "%s" % report.lines)

    finder.running_on_ned_box = lambda: True
    try:
        code, text = run_main([absent, "--repo", str(repo), "--log-store-root", str(log_store), "--box-ssh-host", "",
                               "--timeshift-snapshot-root", str(snapshots), "--skip", "timemachine"], runner)
    finally:
        finder.running_on_ned_box = lambda: False
    check("blob id: main reads 40 hexadecimal characters as a blob id, and exits 0 once Timeshift's copy is made",
          code == 0 and "the version whose git blob id is %s" % absent in text and "timeshift       FOUND" in text,
          "exit=%s\n%s" % (code, text))
    code, text = run_main([finder.git_blob_id_of(b"unseen\n"), "--repo", str(repo), "--log-store-root",
                           str(log_store), "--box-ssh-host", "", "--skip", "timemachine"], runner)
    check("blob id: a blob neither git nor the hook's log knows exits 1", code == 1, "exit=%s\n%s" % (code, text))


# --------------------------------------------------------------------------
# The rerun command in the git-failure message, from a real run of the
# program by its absolute path in another directory. Stand-in commands on
# PATH answer from a table: git fails inside the repository.
# --------------------------------------------------------------------------

STAND_IN_COMMAND = """#!/usr/bin/env python3
import json, os, sys
joined = " ".join([os.path.basename(sys.argv[0])] + sys.argv[1:])
with open(os.environ["STAND_IN_CALLS"], "a") as calls:
    calls.write(joined + "\\n")
for needle, (code, out, err) in json.load(open(os.environ["STAND_IN_TABLE"])):
    if needle in joined:
        sys.stdout.write(out)
        sys.stderr.write(err)
        sys.exit(code)
sys.exit(1)
"""

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp).resolve()
    stand_ins, elsewhere, repo = tmp / "bin", tmp / "elsewhere", tmp / "repo"
    for directory in (stand_ins, elsewhere, repo):
        directory.mkdir()
    for name in ("git",):
        (stand_ins / name).write_text(STAND_IN_COMMAND)
        (stand_ins / name).chmod(0o755)
    table = tmp / "table.json"
    table.write_text(json.dumps([
        ["git -C %s rev-parse --git-dir" % repo, [0, ".git\n", ""]],
        ["rev-parse --show-toplevel", [128, "", "fatal: unable to read index\n"]],
    ]))
    calls = tmp / "calls.txt"
    program = str(Path(finder.__file__).resolve())
    arguments = [str(repo / "a" / "b.md"), "--repo", str(repo), "--found-copies-root", str(tmp / "found"),
                 "--skip", "box", "--skip", "localsnapshots", "--skip", "transcripts", "--skip", "logstore",
                 "--skip", "timemachine"]
    rerun_lines = finder.next_step_lines.git_failure_next_step_lines(
        shlex.join(["python3", program] + arguments), "scripts/find-deleted-path-across-backups.py",
        git_error_line_shown_in_tool_message_to_agent_checked_for_lock_file_path="fatal: unable to read index", text_the_failure_line_contains="git's failure:")
    checkout = str(Path(program).parents[1])
    for how, typed, directory in (("by absolute path from another directory", program, str(elsewhere)),
                                  ("by a path relative to its checkout", os.path.relpath(program, checkout),
                                   checkout)):
        completed = subprocess.run(
            [sys.executable, typed] + arguments, cwd=directory, capture_output=True, text=True,
            env=dict(os.environ, PATH="%s%s%s" % (stand_ins, os.pathsep, os.environ["PATH"]),
                     STAND_IN_TABLE=str(table), STAND_IN_CALLS=str(calls)))
        check("a run %s says what a surface is, that only the git surfaces are unavailable and the others search "
              "the absolute path" % how,
              ("git could not find the top level of the repository at %s. This program searches several surfaces, "
               "the places a deleted file may survive, such as local snapshots, git, git reflog, the log-store, "
               "transcripts, Timeshift and Time Machine, and prints one result line per surface. The git and git "
               "reflog surfaces cannot search, and their result lines will say UNAVAILABLE for this failure. Every "
               "other surface that --skip did not leave out runs as usual, given the absolute path %s unchanged, "
               "since git could not turn it into a path inside the repository; each such surface matches that path "
               "in its own way, and its result line reports that surface's own result, which this git failure does "
               "not affect, though a surface can still be UNAVAILABLE for a reason of its own.\n" % (repo, repo / "a" / "b.md")) in completed.stderr,
              completed.stderr)
        check("... gives the exit status for a find and for no find, and exits 3 when no surface finds the path",
              "If some surface finds the path, this program exits 0 when this program copied a version, 5 when this "
              "program copied no version but printed a command that copies one, and 4 otherwise. If no surface "
              "finds the path, this program exits 3, for an incomplete search.\n" in completed.stderr
              and completed.returncode == 3, "exit %s\n%s" % (completed.returncode, completed.stderr))
        repo_rerun = shlex.join(["python3", program, "--repo", "<checkout>"]
                                + [a for a in arguments if a not in ("--repo", str(repo))])
        check("... and the wrong --repo line gives the whole command, with only the checkout to fill in",
              ("run %s with <checkout> replaced by a checkout of the repository the path was deleted from.\n"
               % repo_rerun) in completed.stderr, "%r\n%s" % (repo_rerun, completed.stderr))
        check("... and names the program's absolute path, with every argument, as the command to rerun",
              completed.stderr.count(rerun_lines) == 1, "%r\n%s" % (rerun_lines, completed.stderr))
    lock_table = tmp / "lock-table.json"
    lock_table.write_text(json.dumps([
        ["git -C %s rev-parse --git-dir" % repo, [0, ".git\n", ""]],
        ["rev-parse --show-toplevel",
         [128, "", "fatal: Unable to create '%s/.git/index.lock': File exists.\n" % repo]],
    ]))
    completed = subprocess.run(
        [sys.executable, program] + arguments, cwd=str(elsewhere), capture_output=True, text=True,
        env=dict(os.environ, PATH="%s%s%s" % (stand_ins, os.pathsep, os.environ["PATH"]),
                 STAND_IN_TABLE=str(lock_table), STAND_IN_CALLS=str(calls)))
    check("... and when git's error names a lock file, the next steps wait for that lock file instead of "
          "offering the misspelt-name step",
          "Git's error names the lock file %s/.git/index.lock: " % repo in completed.stderr
          and "is misspelt" not in completed.stderr, completed.stderr)
    # Both git surfaces skipped, and the path after a -- separator.
    (tmp / "log-store").mkdir()
    skip_both = ["--repo", str(repo), "--found-copies-root", str(tmp / "found"), "--log-store-root", str(tmp / "log-store"),
                 "--skip", "box", "--skip", "localsnapshots", "--skip", "transcripts", "--skip", "timemachine",
                 "--skip", "git", "--skip", "reflog", "--", str(repo / "a" / "b.md")]
    stand_in_environment = dict(os.environ, PATH="%s%s%s" % (stand_ins, os.pathsep, os.environ["PATH"]),
                                STAND_IN_TABLE=str(table), STAND_IN_CALLS=str(calls))
    completed = subprocess.run([sys.executable, program] + skip_both, cwd=str(elsewhere), capture_output=True,
                               text=True, env=stand_in_environment)
    check("with both git surfaces skipped, a git top-level failure prints no git result line and the search exits 1 "
          "when the one surface that ran reports NOT FOUND",
          completed.returncode == 1
          and not any(line.startswith(("git ", "git reflog")) for line in completed.stdout.splitlines()),
          "exit %s\n%s\n%s" % (completed.returncode, completed.stdout, completed.stderr))
    check("... and the message says --skip left both out and gives exit 1 or 3 for no find, not a bare 3",
          "--skip left out the git and git reflog surfaces, so no surface prints a line for this failure." in completed.stderr
          and "If no surface finds the path, this program exits 1, for a search that missed everywhere, when at least "
              "one surface ran and every surface that ran reports NOT FOUND, and 3, for an incomplete search, "
              "otherwise.\n" in completed.stderr
          and "will say UNAVAILABLE" not in completed.stderr, completed.stderr)
    printed = re.search(r"checkout, run (.*) with <checkout> replaced by", completed.stderr)
    check("... and the printed --repo command puts --repo before the -- separator",
          printed is not None and printed.group(1).index("--repo '<checkout>'") < printed.group(1).index(" -- "),
          completed.stderr)
    recovery = subprocess.run(printed.group(1).replace("'<checkout>'", shlex.quote(str(repo))) if printed else "false",
                              shell=True, cwd=str(elsewhere), capture_output=True, text=True, env=stand_in_environment)
    check("... and argparse accepts that command once <checkout> is filled in",
          recovery.returncode != 2 and "usage:" not in recovery.stderr,
          "exit %s\n%s" % (recovery.returncode, recovery.stderr))

# --restore copies the chosen copy to the path and searches nothing.
RESTORE_TOP_LEVEL = ("rev-parse --show-toplevel", top_level_is_the_directory_given)


def run_restore(argv, table=(RESTORE_TOP_LEVEL,)):
    runner = FakeRunner(list(table))
    out, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
        try:
            code = finder.main(argv, runner=runner)
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), errors.getvalue(), runner.calls


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    content = b"\xff\xfe not utf-8 \x00\n"
    copy = tmp / "found" / "b.md-from-git"
    copy.parent.mkdir()
    copy.write_bytes(content)
    repo = tmp / "repo"
    repo.mkdir()
    code, out, errors, calls = run_restore(["deleted/dir/b.md", "--repo", str(repo), "--restore", str(copy)])
    restored = repo / "deleted" / "dir" / "b.md"
    check("--restore copies the copy's bytes to the repo-relative path under the repository's top level, "
          "creating its missing directories, exits 0, says so, and runs no git command but the top-level one",
          code == 0 and restored.is_file() and restored.read_bytes() == content
          and "restored %s to %s" % (copy, restored) in out
          and calls == ["git -C %s rev-parse --show-toplevel" % repo] and errors == "",
          "exit=%s calls=%s\n%s\n%s" % (code, calls, out, errors))

    existing = tmp / "elsewhere" / "c.md"
    existing.parent.mkdir()
    existing.write_bytes(b"what was there before\n")
    subdirectory = repo / "docs"
    subdirectory.mkdir()
    code, out, errors, calls = run_restore(["deleted/f.md", "--repo", str(subdirectory), "--restore", str(copy)],
                                           table=[("rev-parse --show-toplevel", (0, "%s\n" % repo, ""))])
    check("--restore places a relative path under the top level of the repository --repo is in, not under --repo",
          code == 0 and (repo / "deleted" / "f.md").read_bytes() == content
          and not (subdirectory / "deleted").exists(), "exit=%s\n%s\n%s" % (code, out, errors))

    outside = tmp / "outside"
    outside.mkdir()
    code, out, errors, calls = run_restore(["g.md", "--repo", str(outside), "--restore", str(copy)],
                                           table=[("rev-parse --show-toplevel",
                                                   (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
    check("--restore places a relative path under --repo itself when --repo is in no repository",
          code == 0 and (outside / "g.md").read_bytes() == content, "exit=%s\n%s\n%s" % (code, out, errors))

    code, out, errors, calls = run_restore(["h.md", "--repo", str(outside), "--restore", str(copy)],
                                           table=[("rev-parse --show-toplevel", (128, "", "fatal: unable to read index"))])
    check("--restore of a relative path exits 1 and says on stderr what failed when git cannot give the top level",
          code == 1 and "could NOT restore %s to h.md" % copy in errors and "unable to read index" in errors
          and not (outside / "h.md").exists(), "exit=%s\n%s\n%s" % (code, out, errors))

    code, out, errors, calls = run_restore([str(existing), "--repo", str(repo), "--restore", str(copy)])
    check("--restore given an absolute path copies to that path, replacing the file already there",
          code == 0 and existing.read_bytes() == content and calls == [],
          "exit=%s\n%s\n%s" % (code, out, errors))

    missing_copy = tmp / "found" / "never-copied.md"
    code, out, errors, calls = run_restore(["gone/d.md", "--repo", str(repo), "--restore", str(missing_copy)])
    check("--restore of a copy that does not exist exits 1, says on stderr what failed, and writes nothing",
          code == 1 and "could NOT restore %s to %s" % (missing_copy, repo / "gone" / "d.md") in errors
          and "FileNotFoundError" in errors and not (repo / "gone").exists() and out == "",
          "exit=%s\n%s\n%s" % (code, out, errors))

    (repo / "a-file").write_bytes(b"not a directory\n")
    code, out, errors, calls = run_restore(["a-file/e.md", "--repo", str(repo), "--restore", str(copy)])
    check("--restore to a path whose parent is a file exits 1 and says on stderr what failed",
          code == 1 and "could NOT restore %s to %s" % (copy, repo / "a-file" / "e.md") in errors
          and (repo / "a-file").read_bytes() == b"not a directory\n",
          "exit=%s\n%s\n%s" % (code, out, errors))

    code, out, errors, calls = run_restore([finder.git_blob_id_of(content), "--restore", str(copy)])
    check("--restore with a git blob id in place of a path is a usage error, exit 2, searching nothing",
          code == 2 and "--restore needs the path the file was deleted from" in errors and calls == [],
          "exit=%s calls=%s\n%s" % (code, calls, errors))

    code, out, errors, calls = run_restore(["someone@elsewhere:docs/x.md", "--repo", str(repo), "--restore", str(copy)])
    check("--restore with an unknown host's relative path is a usage error, exit 2, running nothing",
          code == 2 and "Give the file's absolute path on elsewhere" in errors and calls == [],
          "exit=%s calls=%s\n%s" % (code, calls, errors))

    code, out, errors, calls = run_restore(["someone@elsewhere:x.md", "--repo", str(repo), "--restore", str(copy)])
    check("--restore with an unknown host's bare file name is a usage error, exit 2, running nothing, "
          "not a write to the repository's file of that name",
          code == 2 and "Give the file's absolute path on elsewhere" in errors and calls == [],
          "exit=%s calls=%s\n%s" % (code, calls, errors))

    # A path written from the current directory is placed from there, as a search reads it, never from the
    # top level: "../up.md" from <repo>/docs is <repo>/up.md, not a file beside the repository.
    directory_before = os.getcwd()
    os.chdir(str(subdirectory))
    try:
        # os.getcwd() gives the resolved directory, such as macOS's /private/var for /var.
        for given, placed in (("../up.md", repo.resolve() / "up.md"), ("./i.md", subdirectory.resolve() / "i.md"),
                              ("sub/../j.md", subdirectory.resolve() / "j.md")):
            code, out, errors, calls = run_restore([given, "--restore", str(copy)],
                                                   table=[("rev-parse --show-toplevel", (0, "%s\n" % repo, ""))])
            check("--restore places %s, run from a subdirectory, from the current directory as a search reads it, "
                  "not from the top level, and runs no git command" % given,
                  code == 0 and placed.read_bytes() == content and "restored %s to %s" % (copy, placed) in out
                  and not (tmp / "up.md").exists() and calls == [], "exit=%s calls=%s\n%s\n%s"
                  % (code, calls, out, errors))
    finally:
        os.chdir(directory_before)

    # "<link>/.." is the directory above where the link leads, as the system resolves it, not the link's own
    # parent, which os.path.abspath would give by collapsing ".." lexically.
    led_to = tmp / "real" / "inner"
    led_to.mkdir(parents=True)
    link = tmp / "link"
    link.symlink_to(led_to)
    code, out, errors, calls = run_restore(["s.md", "--repo", str(link) + "/..", "--restore", str(copy)],
                                           table=[("rev-parse --show-toplevel",
                                                   (128, "", "fatal: not a git repository (or any of the parent directories): .git"))])
    check("--restore with a --repo in no repository whose path holds a symlink and then .. places the file in "
          "the directory the system reaches, not where .. collapsed lexically would",
          code == 0 and (tmp / "real" / "s.md").is_file() and (tmp / "real" / "s.md").read_bytes() == content
          and not (tmp / "s.md").exists(),
          "exit=%s\n%s\n%s" % (code, out, errors))

    # The same for a path written from the current directory: "./link/../d.md" is real/d.md, not ./d.md.
    os.chdir(str(tmp))
    try:
        code, out, errors, calls = run_restore(["./link/../d.md", "--restore", str(copy)])
    finally:
        os.chdir(directory_before)
    check("--restore of a path from the current directory that holds a symlink and then .. places the file in "
          "the directory the system reaches, not where .. collapsed lexically would",
          code == 0 and (tmp / "real" / "d.md").is_file() and (tmp / "real" / "d.md").read_bytes() == content
          and not (tmp / "d.md").exists() and calls == [],
          "exit=%s calls=%s\n%s\n%s" % (code, calls, out, errors))
    symlink_at_path = tmp / "real" / "at-path.md"
    symlink_at_path.symlink_to(tmp / "elsewhere.md")
    os.chdir(str(tmp / "real"))
    try:
        code, out, errors, calls = run_restore(["./at-path.md", "--restore", str(copy)])
    finally:
        os.chdir(directory_before)
    check("--restore keeps the file name as given, replacing a symlink at the path, not the file it leads to",
          code == 0 and not symlink_at_path.is_symlink() and symlink_at_path.read_bytes() == content
          and not (tmp / "elsewhere.md").exists(),
          "exit=%s\n%s\n%s" % (code, out, errors))

    # A path ending in /, . or .. names a directory; placing "./note.md/" followed the symlink note.md and
    # overwrote the file it leads to.
    link_target = tmp / "real" / "link-target.md"
    link_target.write_bytes(b"the symlink's target\n")
    note = tmp / "real" / "note.md"
    note.symlink_to(link_target)
    listing_before = sorted(os.listdir(str(tmp / "real")))
    os.chdir(str(tmp / "real"))
    try:
        for given in ("./note.md/", "./note.md/.", "./note.md/..", "note.md/", ".", "nedlern@ned-box:~/x/.."):
            code, out, errors, calls = run_restore([given, "--restore", str(copy)])
            check("--restore of %s, which names a directory, is a usage error, exit 2, writing nothing" % given,
                  code == 2 and "ends in /, . or .., which names a directory" in errors and calls == []
                  and note.is_symlink() and link_target.read_bytes() == b"the symlink's target\n"
                  and sorted(os.listdir(str(tmp / "real"))) == listing_before,
                  "exit=%s calls=%s listing=%s\n%s\n%s"
                  % (code, calls, sorted(os.listdir(str(tmp / "real"))), out, errors))
    finally:
        os.chdir(directory_before)

    # The scp form naming this machine is placed as the system places it, so ".." climbs from where a
    # symlink leads; another machine's path keeps the lexical form, since its symlinks cannot be read here.
    home = tmp / "home"
    (home / "nedsnodes").mkdir(parents=True)
    (home / "config").mkdir()
    (home / "config" / "nedschorus").symlink_to(home / "nedsnodes" / "inner")
    (home / "nedsnodes" / "inner").mkdir()
    known_homes_before = dict(finder.locator.KNOWN_HOST_HOMES)
    real_gethostname = finder.socket.gethostname
    finder.locator.KNOWN_HOST_HOMES["ned-box"] = str(home)
    try:
        finder.socket.gethostname = lambda: "ned-box"
        code, out, errors, calls = run_restore(["nedlern@ned-box:~/config/nedschorus/../x.md", "--restore", str(copy)])
        on_this_machine = (code, errors, (home / "nedsnodes" / "x.md").is_file(), (home / "config" / "x.md").exists())
        finder.socket.gethostname = lambda: "Els-MacBook-Pro.local"
        from_another_machine = plain("nedlern@ned-box:~/config/nedschorus/../x.md")
    finally:
        finder.socket.gethostname = real_gethostname
        finder.locator.KNOWN_HOST_HOMES.clear()
        finder.locator.KNOWN_HOST_HOMES.update(known_homes_before)
    check("--restore of the scp form naming this machine resolves .. through a symlink as the system does, "
          "not lexically",
          on_this_machine[0] == 0 and on_this_machine[2] and not on_this_machine[3], repr(on_this_machine))
    check("cited query: the scp form naming another machine collapses .. lexically, since that machine's "
          "symlinks cannot be read from here",
          from_another_machine == str(home / "config" / "x.md"), repr(from_another_machine))

    # A symlink to a file standing where a directory should be: the system refuses "./file-link/../e.md"
    # with ENOTDIR, so --restore must refuse it too, not write beside the file the symlink leads to.
    (tmp / "real" / "f.md").write_bytes(b"f\n")
    (tmp / "file-link").symlink_to(tmp / "real" / "f.md")
    os.chdir(str(tmp))
    try:
        code, out, errors, calls = run_restore(["./file-link/../e.md", "--restore", str(copy)])
        try:
            plain("./file-link/../e.md")
            not_a_directory_refusal = None
        except finder.CitedQueryCannotBePlaced as error:
            not_a_directory_refusal = str(error)
    finally:
        os.chdir(directory_before)
    check("--restore of a path through a symlink to a file and then .. is a usage error, exit 2, naming the "
          "file the system cannot pass through, and writes nothing",
          code == 2 and "Not a directory" in errors and os.path.realpath(str(tmp / "real" / "f.md")) in os.path.realpath(
              errors.split("Not a directory: ", 1)[-1].split(". Give", 1)[0])
          and not (tmp / "real" / "e.md").exists() and not (tmp / "e.md").exists() and calls == [],
          "exit=%s calls=%s\n%s\n%s" % (code, calls, out, errors))
    check("cited query: ... and the search is refused the same way, since the system cannot reach that path",
          not_a_directory_refusal is not None and "refuses a directory on its way: Not a directory"
          in not_a_directory_refusal, repr(not_a_directory_refusal))

    # A search placed through a symlink reads where the symlink leads now; a backup from before the symlink
    # was made holds the file under the spelling as written, which git and the git reflog search only inside
    # --repo.
    every_surface = []
    for surface in ("localsnapshots", "git", "reflog", "logstore", "transcripts", "box", "timemachine"):
        every_surface += ["--skip", surface]
    os.chdir(str(tmp))
    try:
        code, through_link, errors, calls = run_restore(["./link/s.md", "--repo", str(repo)] + every_surface)
        code_plain, plain_dir, errors_plain, _ = run_restore(["./real/s.md", "--repo", str(repo)] + every_surface)
    finally:
        os.chdir(directory_before)
    cwd_seen = os.path.realpath(str(tmp))
    check("search through a symlinked directory outside --repo searches once, where the symlink leads, and "
          "says the spelling as written is not searched, and why",
          "./link/s.md runs through a symlink, so this run searches %s, where the symlink leads now. A copy "
          "saved before the symlink was made, under %s, is not searched: git and the git reflog search "
          "the path as typed, without following its symlinks only when it is inside --repo %s."
          % (os.path.join(cwd_seen, "real", "inner", "s.md"), os.path.join(cwd_seen, "link", "s.md"), repo)
          in through_link and through_link.count("Searching every history the Mac and ned-box keep for: ") == 1,
          "exit=%s\n%s\n%s" % (code, through_link, errors))
    check("search with no symlink on the way says nothing about one, and searches once",
          "runs through a symlink" not in plain_dir
          and plain_dir.count("Searching every history the Mac and ned-box keep for: ") == 1,
          "exit=%s\n%s\n%s" % (code_plain, plain_dir, errors_plain))

    finder.locator.KNOWN_HOST_HOMES["ned-box"] = str(home)
    try:
        finder.socket.gethostname = lambda: "ned-box"
        scp_searched = plain("nedlern@ned-box:~/config/nedschorus/x.md")
        scp_as_written = plain("nedlern@ned-box:~/config/nedschorus/x.md", place=os.path.normpath)
    finally:
        finder.socket.gethostname = real_gethostname
        finder.locator.KNOWN_HOST_HOMES.clear()
        finder.locator.KNOWN_HOST_HOMES.update(known_homes_before)
    check("cited query: the scp form naming this machine is searched where its symlink leads, and its "
          "spelling as written stays at hand for the search to name",
          scp_searched == os.path.join(os.path.realpath(str(home)), "nedsnodes", "inner", "x.md")
          and scp_as_written == str(home / "config" / "nedschorus" / "x.md"),
          "%r %r" % (scp_searched, scp_as_written))

    real_expanduser = os.path.expanduser
    os.path.expanduser = lambda given: given
    try:
        code, out, errors, calls = run_restore(["~/home-x.md", "--repo", str(repo), "--restore", str(copy)])
    finally:
        os.path.expanduser = real_expanduser
    check("--restore of a ~/ path no home directory expands is a usage error, exit 2, writing nothing and "
          "running nothing, not a write to <repo>/~/",
          code == 2 and "could not expand '~/home-x.md'" in errors and not (repo / "~").exists() and calls == [],
          "exit=%s calls=%s\n%s" % (code, calls, errors))

    code, out, errors, calls = run_restore(["~tilde.md", "--repo", str(repo), "--restore", str(copy)])
    check("--restore places a name that starts with ~ but not ~/ under the repository's top level, "
          "with no traceback",
          code == 0 and (repo / "~tilde.md").read_bytes() == content, "exit=%s\n%s\n%s" % (code, out, errors))

    spaced = tmp / "repo ending in a space "
    spaced.mkdir()
    code, out, errors, calls = run_restore(["k.md", "--repo", str(spaced), "--restore", str(copy)],
                                           table=[("rev-parse --show-toplevel", (0, "%s\n" % spaced, ""))])
    check("--restore keeps the whitespace that ends the repository's top-level name, and makes no sibling "
          "directory without it",
          code == 0 and (spaced / "k.md").read_bytes() == content
          and not (tmp / "repo ending in a space").exists(), "exit=%s\n%s\n%s" % (code, out, errors))

# --restore says on stderr what a failed put-back left at the path; the put-back itself is tested in
# nn-systems/general-tools/tests/saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common__test.py.
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    content = b"the only copy\n"
    copy = tmp / "found" / "only.md"
    copy.parent.mkdir()
    copy.write_bytes(content)
    code, out, errors, calls = run_restore([str(copy), "--restore", str(copy)])
    check("--restore to the copy itself exits 1, says it could not restore, and leaves the copy whole",
          code == 1 and "SameFileError" in errors and "could NOT restore" in errors and out == ""
          and copy.read_bytes() == content, "exit=%s\n%s\n%s" % (code, out, errors))

    existing = tmp / "kept" / "e.md"
    existing.parent.mkdir()
    existing.write_bytes(b"what was there before\n")
    real_copyfileobj = shutil.copyfileobj

    def copy_then_fail(source, target, *rest):
        target.write(source.read(4))
        raise OSError(errno.ENOSPC, "No space left on device")

    shutil.copyfileobj = copy_then_fail
    try:
        code, out, errors, calls = run_restore([str(existing), "--restore", str(copy)])
        fresh = tmp / "kept" / "new.md"
        fresh_code, fresh_out, fresh_errors, _ = run_restore([str(fresh), "--restore", str(copy)])
    finally:
        shutil.copyfileobj = real_copyfileobj
    check("--restore whose write fails partway exits 1, leaves the file already there as it was, says so, "
          "and leaves no staged file behind",
          code == 1 and existing.read_bytes() == b"what was there before\n"
          and "No space left on device" in errors and "the file already there was left as it was" in errors
          and sorted(p.name for p in existing.parent.iterdir()) == ["e.md"] and out == "",
          "exit=%s %s\n%s\n%s" % (code, sorted(existing.parent.iterdir()), out, errors))
    check("--restore whose write fails partway to a new path exits 1, says nothing was written there, "
          "and leaves nothing there",
          fresh_code == 1 and not fresh.exists() and "nothing was written there" in fresh_errors
          and sorted(p.name for p in existing.parent.iterdir()) == ["e.md"],
          "exit=%s\n%s" % (fresh_code, fresh_errors))

# A copy of this suite whose finder raises on import, as an unhandled error or a Ctrl-C would, still removes
# its found-copies scratch folder.
for raised in ("RuntimeError('a case raised')", "KeyboardInterrupt()"):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        copy, copy_temp = tmp / "scripts", tmp / "temp"
        copy.mkdir()
        copy_temp.mkdir()
        (tmp / "nn-systems" / "general-tools").mkdir(parents=True)
        shutil.copy(__file__, copy / Path(__file__).name)
        shutil.copy(Path(__file__).with_name("git-redirecting-environment-removal-test-fixture.py"), copy)
        shutil.copy(Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
                    / "git_redirecting_environment_variables_removal__common.py", tmp / "nn-systems" / "general-tools")
        (copy / "find-deleted-path-across-backups.py").write_text("raise %s\n" % raised)
        completed = subprocess.run([sys.executable, str(copy / Path(__file__).name)], capture_output=True, text=True,
                                   env=dict(os.environ, TMPDIR=str(copy_temp)))
        left = sorted(entry.name for entry in copy_temp.iterdir())
        check("a run whose finder raises %s exits nonzero and leaves no found-copies scratch folder" % raised,
              completed.returncode != 0 and left == [] and raised.split("(")[0] in completed.stderr,
              "exit %s, left %s\n%s" % (completed.returncode, left, completed.stderr[-2000:]))

def main_through_symlink_with_other_surfaces_recorded(repo, argv, searched_by=None, time_machine_dates=None):
    """Run main() from repo, as on ned-box, with every surface but git and the git reflog replaced by a NOT FOUND
    recorder, which puts what that surface was asked for in searched_by under its name. time_machine_dates, when
    given, gets each newest_date_held the Time Machine search is given."""
    searched_by = {} if searched_by is None else searched_by
    replaced = {"running_on_ned_box": finder.running_on_ned_box}
    finder.running_on_ned_box = lambda hostname=None: True

    def recorder(name):
        def record(wanted, *args, **kwargs):
            searched_by[name] = wanted
            if name == "search_time_machine" and time_machine_dates is not None:
                time_machine_dates.append(args[0] if args else kwargs.get("newest_date_held"))
            return finder.SurfaceReport(name, finder.NOT_FOUND, ["(recorded by the test)"])
        return record

    for name in ("search_local_snapshots", "search_log_store", "search_transcripts", "search_timeshift",
                 "search_time_machine"):
        replaced[name] = getattr(finder, name)
        setattr(finder, name, recorder(name))
    os.chdir(str(repo))
    try:
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            code = finder.main(argv, runner=RunsLocallyRefusesSsh([]))
    finally:
        os.chdir(directory_before)
        for name, function in replaced.items():
            setattr(finder, name, function)
    return code, captured.getvalue()


# --skip git and --skip reflog, as scripts/locate-file-copies-across-machines.py gives them after its own git
# search: the run's line, the second header and the second pass name only the git surfaces not skipped.
with tempfile.TemporaryDirectory() as tmp:
    repo = git_fixture_repo(tmp)
    Path(repo, "real-a").mkdir()
    Path(repo, "a").symlink_to("real-a")
    code, both_skipped = main_through_symlink_with_other_surfaces_recorded(
        repo, ["./a/b.md", "--repo", ".", "--skip", "git", "--skip", "reflog", "--skip", "box"])
    check("search through a symlink with git and the git reflog both skipped prints no as-written pass, and "
          "says the spelling as written is not searched because both are skipped",
          "then also search" not in both_skipped
          and both_skipped.count("Searching every history the Mac and ned-box keep for: ") == 1
          and "./a/b.md runs through a symlink, so this run searches real-a/b.md, where the symlink leads now. "
              "A copy saved before the symlink was made, under a/b.md, is not searched: git and the git "
              "reflog search the path as typed, without following its symlinks, and this run skips both." in both_skipped
          and not any(l.startswith("git") for l in both_skipped.splitlines()),
          "exit=%s\n%s" % (code, both_skipped))
    code, reflog_skipped = main_through_symlink_with_other_surfaces_recorded(
        repo, ["./a/b.md", "--repo", ".", "--skip", "reflog", "--skip", "box"])
    check("... and with only the git reflog skipped, the line names git alone, and the as-written pass runs git",
          "and git then also searches a/b.md, the path as typed, without following its symlinks" in reflog_skipped
          and not any(l.startswith("git reflog") for l in reflog_skipped.splitlines())
          and sum(1 for l in reflog_skipped.splitlines() if l.startswith("git ")) == 2 and code == 0,
          "exit=%s\n%s" % (code, reflog_skipped))

# A directory inside the repository that is now a symlink to the top level: the spelling as written keeps it,
# a/b.md, since the walk up stops at the outermost ancestor that leads to the top level, not at a/ itself.
with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp, "repo")
    repo.mkdir()
    Path(repo, "a").symlink_to(".")
    top_level_runner = FakeRunner([("rev-parse --show-toplevel", (0, "%s\n" % repo, ""))])
    as_written, top = finder._repo_relative_form(str(Path(repo, "a", "b.md")), str(repo), top_level_runner,
                                                 spelling_as_written=True)
    check("the spelling as written of <repo>/a/b.md, where a/ is a symlink to the top level, is a/b.md",
          as_written == "a/b.md" and top == os.path.realpath(str(repo)), repr((as_written, top)))

# The spelling as written suffix-matches the very path the first pass found: git holds sub/docs/x.md, and
# docs/ now leads to sub/docs/, so docs/x.md falls back to that path. The version is not reported or copied
# twice.
with tempfile.TemporaryDirectory() as tmp:
    repo = Path(tmp, "repo")
    Path(repo, "sub", "docs").mkdir(parents=True)
    Path(repo, "sub", "docs", "x.md").write_text("x\n")
    for git_arguments in (["init", "-q", "-b", "main"], ["add", "sub/docs/x.md"], ["commit", "-q", "-m", "add x"]):
        subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "user.name=fixture",
                        "-c", "user.email=fixture@example.com"] + git_arguments, check=True,
                       env={k: v for k, v in os.environ.items() if k != "GIT_DIR"},
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    Path(repo, "docs").symlink_to("sub/docs")
    code, text = main_through_symlink_with_other_surfaces_recorded(
        repo, ["./docs/x.md", "--repo", ".", "--skip", "reflog", "--skip", "box"])
    git_lines = [l for l in text.splitlines() if l.startswith("git ")]
    check("search through a symlink whose spelling as written finds only the version the first pass found "
          "reports it once: git FOUND, then git NOT FOUND saying it was already reported, one copy",
          code == 0 and len(git_lines) == 2 and "NOT FOUND" not in git_lines[0] and "NOT FOUND" in git_lines[1]
          and "every version found under docs/x.md is one already reported above, so none is copied again" in text
          and "x-2.md" not in text,
          "exit=%s\n%s" % (code, text))

# A search for a path the system cannot reach now, through a symlink to a file, reads the spelling as written
# and says so, since git can still hold it; only --restore refuses it.
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    Path(tmp, "real").mkdir()
    Path(tmp, "real", "f.md").write_text("f\n")
    Path(tmp, "file-link").symlink_to(tmp / "real" / "f.md")
    skip_all = []
    for surface in ("localsnapshots", "git", "reflog", "logstore", "transcripts", "box", "timemachine"):
        skip_all += ["--skip", surface]
    os.chdir(str(tmp))
    try:
        code, out, errors, _ = run_restore(["./file-link/sub/old.md", "--repo", str(tmp)] + skip_all)
    finally:
        os.chdir(directory_before)
    check("search for a path the system cannot reach now is not a usage error: it says so and searches the "
          "spelling as written, once",
          code != 2 and "./file-link/sub/old.md cannot be placed where its symlinks lead now, because the system "
                        "refuses a directory on its way: Not a directory" in out
          and "The search takes it as written, %s." % os.path.join(os.path.realpath(str(tmp)), "file-link", "sub", "old.md") in out
          and out.count("Searching every history the Mac and ned-box keep for: ") == 1
          and "runs through a symlink" not in out,
          "exit=%s\n%s\n%s" % (code, out, errors))

# An absolute path outside --repo through a symlink whose target is inside it: git searches where the symlink
# leads, and the run says the spelling as written, outside --repo, is not searched.
with tempfile.TemporaryDirectory() as tmp:
    repo = git_fixture_repo(tmp)
    Path(repo, "real-a").mkdir()
    Path(tmp, "out-link").symlink_to(Path(repo, "real-a"))
    given = str(Path(tmp, "out-link", "b.md"))
    code, text = main_through_symlink_with_other_surfaces_recorded(repo, [given, "--repo", ".", "--skip", "box"])
    check("search for an absolute path outside --repo through a symlink into it says the spelling as written "
          "is not searched, and searches once",
          "%s runs through a symlink, so this run searches real-a/b.md, where the symlink leads now. A copy "
          "saved before the symlink was made, under %s, is not searched: git and the git reflog search "
          "the path as typed, without following its symlinks only when it is inside --repo ." % (given, given) in text
          and text.count("Searching every history the Mac and ned-box keep for: ") == 1,
          "exit=%s\n%s" % (code, text))

# Timeshift searched too: it tests the spelling as written when the query is a full path, so each line must say
# so exactly when Timeshift was given that spelling.
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    repo = os.path.realpath(git_fixture_repo(tmp))
    Path(repo, "real-a").mkdir()
    Path(repo, "a").symlink_to("real-a")
    Path(repo, "real-a", "name-link.md").symlink_to("target.md")
    Path(repo, "file-link").symlink_to("real-a/plain.md")
    Path(repo, "real-a", "plain.md").write_text("plain\n")
    Path(tmp, "out-link").symlink_to(Path(repo, "real-a"))
    typed, led = os.path.join(repo, "a", "b.md"), os.path.join(repo, "real-a", "b.md")
    both_tested = "Timeshift tests both spellings in every snapshot"

    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(repo, [typed, "--repo", "."], given)
    check("search for a full path through a symlink: Timeshift is given both spellings, and the line says so",
          given["search_timeshift"] == [typed, led] and "git and the git reflog then also search a/b.md" in text
          and both_tested in text, "%s\n%s" % (given, text))
    check("... and the local snapshots, the log-store, the transcripts and Time Machine are given only where the "
          "symlink leads", set(given) == {"search_local_snapshots", "search_log_store", "search_transcripts",
                                          "search_timeshift", "search_time_machine"}
          and all(wanted == "real-a/b.md" for name, wanted in given.items() if name != "search_timeshift"), repr(given))
    for skipped in ("timeshift", "box"):
        given = {}
        _, text = main_through_symlink_with_other_surfaces_recorded(repo, [typed, "--repo", ".", "--skip", skipped],
                                                                    given)
        check("... and with --skip %s, the line says nothing of Timeshift" % skipped,
              "search_timeshift" not in given and "then also search a/b.md" in text and "Timeshift tests" not in text,
              "%s\n%s" % (given, text))

    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(repo, ["./a/b.md", "--repo", "."], given)
    check("search for ./a/b.md through a symlink: Timeshift is given only where it leads, and the line says nothing of "
          "Timeshift", given["search_timeshift"] == [led] and "then also search a/b.md" in text
          and "Timeshift tests" not in text, "%s\n%s" % (given, text))
    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(repo, ["./a/name-link.md", "--repo", "."], given)
    check("search for ./a/name-link.md, itself a symlink: Timeshift is given two paths, neither as written, and the "
          "line says nothing of Timeshift",
          given["search_timeshift"] == [os.path.join(repo, "real-a", "name-link.md"),
                                        os.path.join(repo, "real-a", "target.md")]
          and "then also search a/name-link.md" in text and "Timeshift tests" not in text, "%s\n%s" % (given, text))

    skip_git = ["--skip", "git", "--skip", "reflog"]
    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(repo, [typed, "--repo", "."] + skip_git, given)
    check("search for a full path through a symlink with git and the git reflog skipped says only Timeshift searches "
          "the spelling as written", given["search_timeshift"] == [typed, led]
          and "under a/b.md, is searched only by Timeshift: git and the git reflog search the path as typed, without following its symlinks, "
              "and this run skips both." in text, "%s\n%s" % (given, text))
    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(repo, ["./a/b.md", "--repo", "."] + skip_git, given)
    check("... and for ./a/b.md, which Timeshift is not given as written, says it is not searched",
          given["search_timeshift"] == [led] and "under a/b.md, is not searched: git and the git reflog search the "
          "path as typed, without following its symlinks, and this run skips both." in text, "%s\n%s" % (given, text))

    outside = os.path.join(tmp, "out-link", "b.md")
    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(repo, [outside, "--repo", "."], given)
    check("search for a full path outside --repo through a symlink into it says only Timeshift searches the spelling "
          "as written", given["search_timeshift"] == [outside, led]
          and "under %s, is searched only by Timeshift: git and the git reflog search the path as typed, without following its symlinks only "
              "when it is inside --repo ." % outside in text, "%s\n%s" % (given, text))

    given = {}
    _, text = main_through_symlink_with_other_surfaces_recorded(
        repo, ["./file-link/sub/old.md", "--repo", "."], given)
    check("search for a path the system cannot reach gives Timeshift the spelling as written, and every other surface "
          "the same, repo-relative, and does not say every surface tests it unresolved, since the local snapshots "
          "follow its symlinks",
          given == {"search_timeshift": [os.path.join(repo, "file-link", "sub", "old.md")],
                    "search_local_snapshots": "file-link/sub/old.md", "search_log_store": "file-link/sub/old.md",
                    "search_transcripts": "file-link/sub/old.md", "search_time_machine": "file-link/sub/old.md"}
          and "The search takes it as written, %s." % os.path.join(repo, "file-link", "sub", "old.md") in text
          and "very surface searches" not in text
          and finder._local_snapshot_probe_path("file-link/sub/old.md", repo, finder.run_command)[0]
          == os.path.join(repo, "real-a", "plain.md", "sub", "old.md"), "%s\n%s" % (given, text))

# A path spelled inside --repo whose symlink leads outside it: git can hold it only under the spelling as
# written, so git and the git reflog search that spelling, once, and every other surface searches what it did.
def repo_whose_out_leads_outside(tmp, out_in_history):
    """<tmp>/home/repo, whose history holds other/y.md, and out/x.md too when out_in_history, and whose out is now
    a symlink to <tmp>/elsewhere. Returns (repo, elsewhere), both as realpath gives them."""
    tmp = os.path.realpath(tmp)
    repo = Path(tmp, "home", "repo")
    Path(repo, "other").mkdir(parents=True)
    Path(repo, "sub").mkdir()

    def git(*args, date="2026-08-09T10:00:00"):
        env = {k: v for k, v in os.environ.items() if k != "GIT_DIR"}
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
        subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "user.name=fixture",
                        "-c", "user.email=fixture@example.com"] + list(args),
                       check=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    git("init", "-q", "-b", "main")
    Path(repo, "other", "y.md").write_text("y\n")
    git("add", "other/y.md")
    git("commit", "-q", "-m", "add other/y.md")
    if out_in_history:
        Path(repo, "out").mkdir()
        Path(repo, "out", "x.md").write_text("x\n")
        git("add", "out/x.md")
        git("commit", "-q", "-m", "add out/x.md", date="2026-08-10T10:00:00")
        git("rm", "-q", "-r", "out")
        git("commit", "-q", "-m", "delete out", date="2026-08-11T10:00:00")
    elsewhere = Path(tmp, "elsewhere")
    elsewhere.mkdir()
    Path(repo, "out").symlink_to(elsewhere)
    return str(repo), str(elsewhere)


GIT_SURFACE_LINE = re.compile(r"^(git|git reflog) +(FOUND|NOT FOUND|UNAVAILABLE)$")
ONLY_GIT_AND_REFLOG = ["--skip", "localsnapshots", "--skip", "logstore", "--skip", "transcripts", "--skip", "box",
                       "--skip", "timemachine"]


def git_surfaces_reported(text):
    return [GIT_SURFACE_LINE.match(l).group(1) for l in text.splitlines() if GIT_SURFACE_LINE.match(l)]


for held in (True, False):
    with tempfile.TemporaryDirectory() as tmp:
        repo, elsewhere = repo_whose_out_leads_outside(tmp, held)
        for given in (os.path.join(repo, "out", "x.md"), "./out/x.md"):
            code, text = main_through_symlink_with_other_surfaces_recorded(repo, [given, "--repo", "."]
                                                                           + ONLY_GIT_AND_REFLOG)
            statuses = [GIT_SURFACE_LINE.match(l).group(2) for l in text.splitlines() if GIT_SURFACE_LINE.match(l)]
            check("search for %s, whose symlink leads outside --repo, %s out/x.md in git: git and the git reflog "
                  "are each reported once, as searched, no \"Could NOT search\" line is printed, and it exits %d"
                  % (given, "holding" if held else "not holding", 0 if held else 1),
                  git_surfaces_reported(text) == ["git", "git reflog"]
                  and statuses == ["FOUND" if held else "NOT FOUND", "NOT FOUND"]
                  and "Could NOT search" not in text and "UNAVAILABLE" not in text
                  and text.count("Searching every history the Mac and ned-box keep for: ") == 1
                  and code == (0 if held else 1), "exit=%s\n%s" % (code, text))

with tempfile.TemporaryDirectory() as tmp:
    repo, elsewhere = repo_whose_out_leads_outside(tmp, True)
    typed, led = os.path.join(repo, "out", "x.md"), os.path.join(elsewhere, "x.md")
    home = os.path.dirname(repo)

    def leaves_repo_line(given, searchers, wanted, where, repo_named="."):
        return ("%s runs through a symlink that leads outside --repo %s, so %s %s out/x.md, the path as typed, "
                "without following its symlinks, under which a commit from before the symlink was made holds the "
                "file, and every other history this run searches, meaning each backup or record of past versions, "
                "looks for %s, %s. A copy saved before the symlink was made is searched only by %s."
                % (given, repo_named, searchers, "search" if " and " in searchers else "searches", wanted, where,
                   searchers))

    for given, wanted, where in ((typed, typed, "as typed"), ("./out/x.md", led, "where the symlink leads now")):
        code, text = main_through_symlink_with_other_surfaces_recorded(repo, [given, "--repo", "."]
                                                                       + ONLY_GIT_AND_REFLOG)
        check("search for %s, whose symlink leads outside --repo, says git and the git reflog search out/x.md, and "
              "the other surfaces %s, %s" % (given, wanted, where),
              leaves_repo_line(given, "git and the git reflog", wanted, where) in text
              and (given == "./out/x.md" or "where the symlink leads now" not in text), text)
        check("... and the line for %s says where to look by hand for a copy saved before the symlink was made"
              % given,
              "To look for such a copy by hand, open a snapshot taken before the symlink was made or last "
              "retargeted, and look at %s." % typed in text, text)
        for skipped, searched in (("git", "git reflog"), ("reflog", "git")):
            searchers = {"git": "git", "git reflog": "the git reflog"}[searched]
            code, text = main_through_symlink_with_other_surfaces_recorded(
                repo, [given, "--repo", ".", "--skip", skipped] + ONLY_GIT_AND_REFLOG)
            check("... and with --skip %s, the line for %s names only %s" % (skipped, given, searchers),
                  leaves_repo_line(given, searchers, wanted, where) in text
                  and git_surfaces_reported(text) == [searched], text)
        code, text = main_through_symlink_with_other_surfaces_recorded(
            repo, [given, "--repo", ".", "--skip", "git", "--skip", "reflog"] + ONLY_GIT_AND_REFLOG)
        check("... and with both skipped, the line for %s says it searches %s, %s, and that out/x.md is not searched"
              % (given, wanted, where),
              "%s runs through a symlink, so this run searches %s, %s. A copy saved before the symlink was made, "
              "under out/x.md, is not searched: git and the git reflog search the path as typed, without following its symlinks, and this run "
              "skips both." % (given, wanted, where) in text and git_surfaces_reported(text) == [], text)

    # A ~/ path is searched as typed; a ../ path and the scp form naming this machine are placed where the
    # symlink leads now.
    real_home = os.environ.get("HOME")
    known_homes_before = dict(finder.locator.KNOWN_HOST_HOMES)
    real_gethostname = finder.socket.gethostname
    os.environ["HOME"] = home
    finder.locator.KNOWN_HOST_HOMES["ned-box"] = home
    finder.socket.gethostname = lambda: "ned-box"
    try:
        for given, run_from, wanted, where in (
                ("~/repo/out/x.md", repo, typed, "as typed"),
                ("../out/x.md", os.path.join(repo, "sub"), led, "where the symlink leads now"),
                ("nedlern@ned-box:~/repo/out/x.md", repo, led, "where the symlink leads now")):
            code, text = main_through_symlink_with_other_surfaces_recorded(
                run_from, [given, "--repo", repo] + ONLY_GIT_AND_REFLOG)
            check("search for %s, whose symlink leads outside --repo, says the other surfaces search %s, %s, and "
                  "git and the git reflog out/x.md, once" % (given, wanted, where),
                  leaves_repo_line(given, "git and the git reflog", wanted, where, repo) in text
                  and git_surfaces_reported(text) == ["git", "git reflog"] and code == 0,
                  "exit=%s\n%s" % (code, text))
    finally:
        if real_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = real_home
        finder.locator.KNOWN_HOST_HOMES.clear()
        finder.locator.KNOWN_HOST_HOMES.update(known_homes_before)
        finder.socket.gethostname = real_gethostname

    # The other surfaces are given what they were given before. Time Machine is given the date of the commit that
    # holds out/x.md, which only the git search under the spelling as written finds, when it searches that same
    # file, the path as typed, and no date when it searches where the symlink leads now. Timeshift, given the path as
    # typed, reads it inside each snapshot, so it too searches a copy saved before the symlink was made.
    by_timeshift = ("A copy saved before the symlink was made is searched only by git and the git reflog, and by "
                    "Timeshift, which reads the path as typed inside each snapshot.")
    for given, wanted, timeshift_named, date in ((typed, typed, True, "2026-08-10"), ("./out/x.md", led, False, None)):
        searched_by, dates = {}, []
        code, text = main_through_symlink_with_other_surfaces_recorded(repo, [given, "--repo", "."], searched_by,
                                                                       dates)
        check("search for %s, whose symlink leads outside --repo, gives every other surface %s, Timeshift that path "
              "alone, and Time Machine %s; the line %s Timeshift among the surfaces that search a copy saved before the "
              "symlink"
              % (given, wanted, "the date of the commit that holds out/x.md" if date else "no date",
                 "names" if timeshift_named else "leaves out"),
              searched_by == {"search_local_snapshots": wanted, "search_log_store": wanted,
                              "search_transcripts": wanted, "search_timeshift": [wanted],
                              "search_time_machine": wanted}
              and dates == [date] and (by_timeshift in text) == timeshift_named
              and ("searched only by git and the git reflog." in text) != timeshift_named
              and "Timeshift tests" not in text and code == 0,
              "%s %s exit=%s\n%s" % (searched_by, dates, code, text))

# A full path whose last component is itself the symlink that leads outside --repo: Time Machine searches that
# path as typed, the same path git dates, so it is given git's date.
with tempfile.TemporaryDirectory() as tmp:
    tmp = os.path.realpath(tmp)
    repo = Path(tmp, "home", "repo")
    repo.mkdir(parents=True)

    def final_component_git(*args, date="2026-08-09T10:00:00"):
        env = {k: v for k, v in os.environ.items() if k != "GIT_DIR"}
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = date
        subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "user.name=fixture",
                        "-c", "user.email=fixture@example.com"] + list(args),
                       check=True, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    final_component_git("init", "-q", "-b", "main")
    Path(repo, "x.md").write_text("x\n")
    final_component_git("add", "x.md")
    final_component_git("commit", "-q", "-m", "add x.md", date="2026-08-10T10:00:00")
    final_component_git("rm", "-q", "x.md")
    final_component_git("commit", "-q", "-m", "delete x.md", date="2026-08-11T10:00:00")
    Path(tmp, "elsewhere").mkdir()
    Path(repo, "x.md").symlink_to(Path(tmp, "elsewhere", "x.md"))
    typed_final = str(Path(repo, "x.md"))
    searched_by, dates = {}, []
    code, text = main_through_symlink_with_other_surfaces_recorded(str(repo), [typed_final, "--repo", "."],
                                                                   searched_by, dates)
    check("search for %s, itself a symlink that leads outside --repo, gives Time Machine that path and the date of "
          "the commit that holds x.md" % typed_final,
          searched_by.get("search_time_machine") == typed_final and dates == ["2026-08-10"],
          "%s %s exit=%s\n%s" % (searched_by, dates, code, text))

# Removed here, before the exit status is decided, so a failed removal fails the suite; an atexit
# callback that raises leaves the exit status 0.
try:
    shutil.rmtree(FOUND_COPIES_SCRATCH)
except OSError as error:
    check("the found-copies scratch folder %s is removed" % FOUND_COPIES_SCRATCH, False,
          "%s: %s" % (type(error).__name__, error))

print()
if failures:
    print("%d case(s) failed: %s" % (len(failures), ", ".join(failures)))
    sys.exit(1)
print("all cases passed")
