#!/usr/bin/env python3
"""Write the file-name list of ned-box's newest Timeshift snapshot; a bare-name backup search reads the newest list.

Usage:
  scripts/timeshift-newest-snapshot-file-name-list-write.py [--snapshot-root DIR] [--list-directory DIR]

Run every hour on ned-box by the scheduled-jobs table. It finds the newest
complete snapshot under the snapshot root: the newest one holding Timeshift's
info.json, which Timeshift writes only once the snapshot is finished. When the list directory already holds that
snapshot's list, it does nothing. Otherwise it runs `find` over the
directories scripts/find-deleted-path-across-backups.py searches by bare name,
inside that snapshot, and writes every path, each ended by a NUL,
gzip-compressed, to <list directory>/<snapshot name>.nul-terminated-paths.gz. A
searched directory reached through a symlink is listed where the symlink leads
inside the snapshot, and not at all when that is not there, so a path whose last
components include that symlink's name is not matched. A searched directory that
is itself a symlink is listed as that one name and not walked. Not handled: a
symlink above a searched directory that leads, inside the snapshot, to the
snapshot's root itself, as `/home/nedlern/agents` linked to `../..` would; the
searched directories under it are then left out of the list, and nothing is
printed about them. The list is
written to a temporary file and renamed into place only when `find` succeeded;
then the lists of older snapshots are deleted.

A `find` over one snapshot takes about 8 minutes on the backup disk, which is
why the search reads this list instead of walking the snapshot's trees.

Prints nothing when it succeeds, except one line for each searched directory
that is a symlink to something the list does not hold. Prints what failed and
exits 1 when the snapshot root is missing or holds no complete snapshot, when
`find` fails, or when a list cannot be written or an older one deleted; the
previous list is then left as it was.
"""

from __future__ import annotations

import argparse
import glob
import gzip
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_finder_spec = importlib.util.spec_from_file_location(
    "find_deleted_path_across_backups", Path(__file__).resolve().with_name("find-deleted-path-across-backups.py"))
finder = importlib.util.module_from_spec(_finder_spec)
_finder_spec.loader.exec_module(finder)


class ListWriteFailure(Exception):
    """A step failed; its text says what, and the old list is left in place."""


class SnapshotRootMissing(ListWriteFailure):
    """The snapshot root is absent, which is what an unmounted backup drive looks like."""


JOB_NAME = "timeshift-newest-snapshot-file-name-list-write"
SCHEDULED_JOBS_TABLE = Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools" / "scheduled-jobs-on-each-machine.json"


def job_owner():
    """Return the agent-seat the scheduled-jobs table names as this job's owner, or the table's path when unreadable."""
    try:
        table = json.loads(SCHEDULED_JOBS_TABLE.read_text())
        return next(job["owner"] for job in table["jobs"] if job["name"] == JOB_NAME)
    except (OSError, ValueError, KeyError, StopIteration, TypeError):
        return "the owner of job %s in %s" % (JOB_NAME, SCHEDULED_JOBS_TABLE)


def newest_snapshot(snapshot_root):
    if not os.path.isdir(snapshot_root):
        raise SnapshotRootMissing("%s does not exist — is the backup drive mounted?" % snapshot_root)
    names = sorted(name for name in os.listdir(snapshot_root)
                   if finder.timeshift_snapshot_find_localhost_subdirectory_or_none_if_not_real_directory(snapshot_root, name)
                   and os.path.isfile(os.path.join(snapshot_root, name, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER)))
    if not names:
        raise ListWriteFailure("%s holds no complete snapshot, one with %s"
                               % (snapshot_root, finder.TIMESHIFT_SNAPSHOT_COMPLETE_MARKER))
    return names[-1]


def snapshot_search_bases(snapshot_root, snapshot, search_roots):
    """Return what find lists, the search roots inside the snapshot, and the symlinks among them.

    A symlink above a root is followed inside the snapshot, since one followed out of it would list live files. A
    root that is a symlink is not followed: find lists a symlink it is given as the link."""
    resolve_inside = finder.timeshift_snapshot_path_resolve_symlinks_as_if_snapshot_were_root_or_none
    localhost = os.path.join(snapshot_root, snapshot, "localhost")
    bases, links = [], []
    for root in search_roots:
        above = os.path.dirname(root)
        parent = localhost if above == "/" else resolve_inside(localhost, above)
        if parent is None:
            continue
        for path in sorted(glob.glob(os.path.join(glob.escape(parent), os.path.basename(root)))):
            if os.path.islink(path):
                links.append(path)
            if os.path.islink(path) or os.path.isdir(path):
                bases.append(path)
    return list(dict.fromkeys(bases)), links


def symlink_target_is_listed(localhost, link, directories):
    """True when link leads, inside the snapshot, to one of directories or into one."""
    try:
        target = finder.timeshift_snapshot_path_resolve_symlinks_as_if_snapshot_were_root_or_none(
            localhost, link[len(localhost):])
    except OSError:
        return False
    return target is not None and any(target == directory or target.startswith(directory + "/")
                                      for directory in directories)


def write_list(snapshot_root, snapshot, list_directory, search_roots):
    """Write the snapshot's list in list_directory from one find over its search bases."""
    final = os.path.join(list_directory, snapshot + finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX)
    bases, links = snapshot_search_bases(snapshot_root, snapshot, search_roots)
    descriptor, partial = tempfile.mkstemp(prefix=".%s." % snapshot, suffix=".partial", dir=list_directory)
    try:
        with os.fdopen(descriptor, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb") as compressed:
            if bases:
                # stderr goes to a file: a pipe nobody reads while stdout is copied fills, and find then blocks.
                with tempfile.TemporaryFile() as errors:
                    process = subprocess.Popen(["find", *bases, "-print0"], stdout=subprocess.PIPE, stderr=errors)
                    shutil.copyfileobj(process.stdout, compressed)
                    process.wait()
                    errors.seek(0)
                    stderr = errors.read().decode(errors="replace")
                if process.returncode != 0:
                    first = stderr.strip().splitlines()[0] if stderr.strip() else "no error text"
                    raise ListWriteFailure("find over snapshot %s failed (exit %s) — %s"
                                           % (snapshot, process.returncode, first))
        os.replace(partial, final)
    except BaseException:
        Path(partial).unlink(missing_ok=True)
        raise
    directories = [base for base in bases if base not in links]
    for link in links:
        if not symlink_target_is_listed(os.path.join(snapshot_root, snapshot, "localhost"), link, directories):
            print("timeshift-newest-snapshot-file-name-list-write: the search root %s is a symlink to %s, so it is "
                  "listed as that one name and not walked; a bare-name search does not look where it leads"
                  % (ascii(link), ascii(os.readlink(link))))
    return final


def delete_older_lists(list_directory, keep):
    for name in sorted(os.listdir(list_directory)):
        path = os.path.join(list_directory, name)
        # Snapshot names sort by date. A newer list is another run's, which finished while this one was indexing.
        if name.endswith(finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX) and name < os.path.basename(keep):
            os.unlink(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--snapshot-root", default=finder.DEFAULT_TIMESHIFT_SNAPSHOT_ROOT)
    parser.add_argument("--list-directory", default=os.path.expanduser(finder.TIMESHIFT_FILE_NAME_LIST_DIRECTORY))
    args = parser.parse_args(argv)
    try:
        snapshot = newest_snapshot(args.snapshot_root)
        final = os.path.join(args.list_directory, snapshot + finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX)
        if os.path.isfile(final):
            return 0
        os.makedirs(args.list_directory, exist_ok=True)
        final = write_list(args.snapshot_root, snapshot, args.list_directory, finder.DEFAULT_BOX_SEARCH_ROOTS)
        delete_older_lists(args.list_directory, final)
    except (ListWriteFailure, OSError) as failure:
        print("timeshift-newest-snapshot-file-name-list-write: FAILED: %s" % failure, file=sys.stderr)
        if not glob.glob(os.path.join(glob.escape(args.list_directory), "*" + finder.TIMESHIFT_FILE_NAME_LIST_SUFFIX)):
            print("Until this program succeeds, a bare-name search of Timeshift by %s reports Timeshift as not "
                  "searched, because no list is in %s." % (finder.PROGRAM_PATH, args.list_directory), file=sys.stderr)
        if isinstance(failure, SnapshotRootMissing):
            print("Tell the user the backup drive is not mounted on ned-box; once it is, the next hourly run writes "
                  "the list, or run now on ned-box: python3 %s" % finder.TIMESHIFT_FILE_NAME_LIST_WRITE_PROGRAM_PATH,
                  file=sys.stderr)
        else:
            print("Send the FAILED line above to the agent-seat %s, which owns this job; running it again will not "
                  "fix it." % job_owner(), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
