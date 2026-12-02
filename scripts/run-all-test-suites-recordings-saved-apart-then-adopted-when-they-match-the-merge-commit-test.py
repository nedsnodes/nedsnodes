#!/usr/bin/env python3
"""Tests for run-all-test-suites.py's --save-recorded-inputs-to-directory and
adopt_passing_recordings_that_match_the_checkout(), the way merge-lane-2 uses them.

Each case builds a scratch repository whose one suite reads two files, and runs the
real runner as a subprocess on worktrees of it, the way merge-lane-2's head test runs
and its merge program do: selecting by one store, with each pull request's run saving
either into that store or into a directory of its own whose recordings the merge adopts.
Pull request X changes one file the suite reads and merges; pull request Z, built on main
before X merged, changes the other file and is then tested, and never merges; then pull
request A, on main after X, is tested. Whether every run saves into the store, where Z's
recording joins X's, or runs save apart and the merge adopts, A's run leaves the suite out.
The after-merge test run selects by another store, which head test runs never write: its
outdated recording selects the suite on the merge commit, where X's head test run passed it
on the same files, until the merge adopts the store's matching recording into it. A head
test run given the after-merge test run's directory read-only leaves out a suite whose
recording there matches the checkout, while the store holds only an outdated one; a
recording there that does not match, and a directory that is missing or cannot be read,
leave the selection as the store makes it, and the directory is never written.

Run: python3 scripts/run-all-test-suites-recordings-saved-apart-then-adopted-when-they-match-the-merge-commit-test.py   (exit 0 = all passed)
"""

import argparse
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
PROGRAM = SCRIPTS_DIR / "run-all-test-suites.py"
SUITE = "reads-two-files-test.py"
SUITE_BODY = ("import pathlib\n"
              "for name in ('first.txt', 'second.txt'):\n"
              "    pathlib.Path(name).read_text()\n")

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    SCRIPTS_DIR / "git-redirecting-environment-removal-test-fixture.py")
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

# As inside a full run: the fixture suite runs unconfined, without an nn-test-sandbox, whose
# own tests are elsewhere.
os.environ["RUN_ALL_TEST_SUITES_INSIDE_SIGNAL_SANDBOX"] = "1"

_spec = importlib.util.spec_from_file_location("run_all_test_suites", PROGRAM)
runner = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(runner)

failures = []
scratch_directories = []


def check(name, condition, detail=""):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)
        if detail:
            print("      " + str(detail).replace("\n", "\n      "))

# Runs the runner with strace_usable() giving ANSWER, so that a case does not depend on
# whether this machine can trace: the Mac, or a run under an outer strace, cannot.
STRACE_ANSWER_DRIVER_TEMPLATE = r'''
import importlib.util, sys
program_path, *arguments = sys.argv[1:]
spec = importlib.util.spec_from_file_location("run_all_test_suites", program_path)
program = importlib.util.module_from_spec(spec)
sys.argv = [program_path, *arguments]
spec.loader.exec_module(program)
program.strace_usable = lambda: ANSWER
sys.exit(program.main())
'''
STRACE_UNUSABLE_DRIVER = STRACE_ANSWER_DRIVER_TEMPLATE.replace("ANSWER", "None")
STRACE_USABLE_DRIVER = STRACE_ANSWER_DRIVER_TEMPLATE.replace("ANSWER", repr("/usr/bin/strace"))

# Runs the runner with every listing under UNREADABLE refused, as an unreadable directory
# refuses it; mode bits would not, for a process that reads through them, such as root's.
LISTING_REFUSED_UNDER_DIRECTORY_DRIVER_TEMPLATE = r'''
import importlib.util, os, sys
program_path, *arguments = sys.argv[1:]
spec = importlib.util.spec_from_file_location("run_all_test_suites", program_path)
program = importlib.util.module_from_spec(spec)
sys.argv = [program_path, *arguments]
spec.loader.exec_module(program)
unreadable = os.path.realpath(UNREADABLE)
real_listdir = os.listdir

def listdir_refusing_under_unreadable(path="."):
    resolved = os.path.realpath(path)
    if resolved == unreadable or resolved.startswith(unreadable + os.sep):
        print(f"injected listing refusal: {path}", file=sys.stderr)
        raise PermissionError(13, "Permission denied", str(path))
    return real_listdir(path)

os.listdir = listdir_refusing_under_unreadable
sys.exit(program.main(arguments))
'''

# Runs the runner with every file creation and removal under UNWRITABLE refused, as a
# read-only directory refuses them; mode bits would not, for a process that writes through
# them, such as root's.
WRITES_REFUSED_UNDER_DIRECTORY_DRIVER_TEMPLATE = r'''
import importlib.util, os, sys
program_path, *arguments = sys.argv[1:]
spec = importlib.util.spec_from_file_location("run_all_test_suites", program_path)
program = importlib.util.module_from_spec(spec)
sys.argv = [program_path, *arguments]
spec.loader.exec_module(program)
unwritable = os.path.realpath(UNWRITABLE)
real_open, real_unlink = os.open, os.unlink

def under_unwritable(path):
    resolved = os.path.realpath(path)
    return resolved == unwritable or resolved.startswith(unwritable + os.sep)

def refused(kind, path):
    print(f"injected {kind} refusal: {path}", file=sys.stderr)
    return PermissionError(13, "Permission denied", str(path))

def open_refusing_creation_under_unwritable(path, flags, *rest, **keywords):
    if flags & os.O_CREAT and under_unwritable(path):
        raise refused("creation", path)
    return real_open(path, flags, *rest, **keywords)

def unlink_refusing_under_unwritable(path, *rest, **keywords):
    if under_unwritable(path):
        raise refused("removal", path)
    return real_unlink(path, *rest, **keywords)

os.open = open_refusing_creation_under_unwritable
os.unlink = unlink_refusing_under_unwritable
sys.exit(program.main(arguments))
'''

# Runs the runner with its save failing and, right after the run reads a recording, another
# run's save replacing that file.
SAVE_FAILS_AFTER_ANOTHER_RUN_SAVES_DRIVER = r'''
import importlib.util, os, sys
program_path, *arguments = sys.argv[1:]
spec = importlib.util.spec_from_file_location("run_all_test_suites", program_path)
program = importlib.util.module_from_spec(spec)
sys.argv = [program_path, *arguments]
spec.loader.exec_module(program)
real_load = program.recordings_of_suite_newest_first_with_files_and_identities
replaced = []

def load_then_another_run_saves(directory, suite):
    found = real_load(directory, suite)
    if not replaced and found:
        replaced.append(directory)
        target = found[0][1]
        newer = target.with_name(target.name + ".newer")
        newer.write_text(target.read_text() + " ")
        os.replace(newer, target)
    return found

def save_fails(directory, recording, checkout):
    raise OSError("injected save failure")

program.recordings_of_suite_newest_first_with_files_and_identities = load_then_another_run_saves
program.save_recording = save_fails
sys.exit(program.main(arguments))
'''

# Runs the runner with each save's removal of other recordings reporting one it could not remove.
REMOVAL_AFTER_SAVE_FAILS_DRIVER = r'''
import importlib.util, sys
program_path, *arguments = sys.argv[1:]
spec = importlib.util.spec_from_file_location("run_all_test_suites", program_path)
program = importlib.util.module_from_spec(spec)
sys.argv = [program_path, *arguments]
spec.loader.exec_module(program)
program.remove_other_recordings_matching_the_checkout_then_the_oldest = (
    lambda directory, saved, checkout: ["injected: an older recording could not be removed"])
sys.exit(program.main(arguments))
'''

# Runs the runner with its save failing, and the removal after it failing before it starts.
SAVE_AND_REMOVAL_FAIL_DRIVER = r'''
import importlib.util, sys
program_path, *arguments = sys.argv[1:]
spec = importlib.util.spec_from_file_location("run_all_test_suites", program_path)
program = importlib.util.module_from_spec(spec)
sys.argv = [program_path, *arguments]
spec.loader.exec_module(program)

def save_fails(*arguments):
    raise OSError("injected save failure")

def lock_fails(*arguments):
    raise OSError("injected lock failure")

program.save_recording = save_fails
program.remove_recordings_matching_the_checkout_if_unchanged = lock_fails
sys.exit(program.main(arguments))
'''


def git(repo, *arguments):
    return subprocess.run(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null",
                           "-c", "user.name=fixture", "-c", "user.email=fixture@invalid",
                           "-c", "commit.gpgsign=false", *arguments],
                          capture_output=True, text=True, check=True).stdout.strip()


def commit(repo, files, message):
    for relative, body in files.items():
        (repo / relative).write_text(body)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class Scratch:
    """A repository with main at M0, and worktrees made from it as each case needs."""

    def __init__(self):
        self.root = pathlib.Path(tempfile.mkdtemp(prefix="recordings-adopted-test-"))
        scratch_directories.append(self.root)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        self.m0 = commit(self.repo, {SUITE: SUITE_BODY, "first.txt": "0\n",
                                     "second.txt": "0\n", "unread.txt": "0\n"}, "M0")
        self.runs = 0

    def worktree(self, name, base, files=None):
        path = self.root / name
        git(self.repo, "worktree", "add", "-q", "--detach", str(path), base)
        if files:
            commit(path, files, name)
        return path, git(path, "rev-parse", "HEAD")

    def run(self, checkout, since=None, store="store", save_to=None, driver=None,
            read_only=None, extra=()):
        self.runs += 1
        command = [sys.executable, *(["-c", driver] if driver else []), str(PROGRAM),
                   "--checkout", str(checkout),
                   "--log-dir", str(self.root / f"logs-{self.runs}"),
                   "--lock-file", str(self.root / "run.lock"),
                   "--recorded-inputs-directory", str(self.root / store),
                   "--suite-files-only-strace-saw-lists-directory", str(self.root / "strace-lists")]
        if since is not None:
            command += ["--only-suites-whose-recorded-inputs-changed-since", since]
        if save_to is not None:
            command += ["--save-recorded-inputs-to-directory", str(self.root / save_to)]
        if read_only is not None:
            command += [
                "--also-leave-out-suites-whose-recorded-inputs-in-read-only-directory-match-checkout",
                str(self.root / read_only)]
        command += list(extra)
        return subprocess.run(command, capture_output=True, text=True, check=False,
                              stdin=subprocess.DEVNULL)

    def recording(self, store):
        """The suite's newest recording in store, or None when it has none."""
        for directory in (self.root / store).glob("*/"):
            found = runner.recordings_of_suite_newest_first(directory, SUITE)
            if found:
                return found[0]
        return None


def plant(recordings_dir, recording):
    """Write recording into recordings_dir as a run saves it, with no run's removals."""
    directory = runner.suite_recordings_directory(recordings_dir, SUITE)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (runner.recording_inputs_key(recording) + ".json")
    path.write_text(json.dumps(recording))
    return path


def selection_line(result):
    return next((line for line in result.stdout.splitlines()
                 if line.startswith((f"SELECTED {SUITE}:", f"NOT SELECTED {SUITE}:"))),
                result.stdout + result.stderr)


def x_merges_then_z_and_a_are_tested(save_apart):
    """Return (A's run, the scratch) after the sequence the docstring describes."""
    scratch = Scratch()
    main_checkout, _ = scratch.worktree("main-at-m0", scratch.m0)
    scratch.run(main_checkout)
    x_checkout, _ = scratch.worktree("pr-x", scratch.m0, {"first.txt": "x\n"})
    scratch.run(x_checkout, since=scratch.m0, save_to="pr-x-recordings" if save_apart else None)
    git(scratch.repo, "merge", "-q", "--ff-only", git(x_checkout, "rev-parse", "HEAD"))
    m1 = git(scratch.repo, "rev-parse", "HEAD")
    merge_commit_checkout, _ = scratch.worktree("merge-commit", m1)
    adopted = (runner.adopt_passing_recordings_that_match_the_checkout(
        merge_commit_checkout, scratch.root / "store", [scratch.root / "pr-x-recordings"])
        if save_apart else None)
    z_checkout, _ = scratch.worktree("pr-z", scratch.m0, {"second.txt": "z\n"})
    scratch.run(z_checkout, since=scratch.m0, save_to="pr-z-recordings" if save_apart else None)
    a_checkout, _ = scratch.worktree("pr-a", m1, {"unread.txt": "a\n"})
    return scratch.run(a_checkout, since=m1), scratch, adopted


def directory_contents(directory):
    return {str(path.relative_to(directory)): path.read_bytes() if path.is_file() else None
            for path in sorted(directory.rglob("*"))}


def head_test_runs_while_the_after_merge_test_run_runs():
    """Main moves from M0 to M1, which changes a file the suite reads; the store still holds
    the recording made on M0, and the after-merge test run on M1 has saved its passing
    recording in its own directory. Pull request A, on M1, changes a file the suite does not
    read."""
    scratch = Scratch()
    main_checkout, _ = scratch.worktree("main-at-m0", scratch.m0)
    scratch.run(main_checkout)
    m1 = commit(scratch.repo, {"first.txt": "1\n"}, "M1")
    merge_commit_checkout, _ = scratch.worktree("merge-commit", m1)
    scratch.run(merge_commit_checkout, since=scratch.m0, store="after-merge")
    after_merge = scratch.root / "after-merge"
    matching = scratch.recording("after-merge")
    a_checkout, _ = scratch.worktree("pr-a", m1, {"unread.txt": "a\n"})
    store_reason = (f"SELECTED {SUITE}: none of its 1 recordings matches the checkout; the "
                    f"newest: it read another copy of first.txt than the checkout holds")
    without = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings")
    check("reproduced: a head test run selecting by the store alone selects a suite whose "
          "recording matching main is saved only where the after-merge test run saves",
          selection_line(without) == store_reason, selection_line(without))

    before = directory_contents(after_merge)
    leaves_out = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings",
                             read_only="after-merge")
    where = runner.recordings_directory_for(after_merge, scratch.repo)
    check("given the after-merge test run's directory read-only, the head test run leaves "
          "out the suite whose recording there matches the checkout, and says which "
          "directory's recording left it out",
          selection_line(leaves_out).startswith(
              f"NOT SELECTED {SUITE}: its recordings in {where}, which this run only reads, "
              f"leave it out: a passing recording of ") and leaves_out.returncode == 0,
          selection_line(leaves_out) + leaves_out.stderr)
    check("the head test run writes nothing in the directory it reads read-only",
          directory_contents(after_merge) == before)

    b_checkout, _ = scratch.worktree("pr-b", m1, {"first.txt": "b\n"})
    reads_the_change = scratch.run(b_checkout, since=m1, save_to="pr-b-recordings",
                                   read_only="after-merge")
    check("a suite whose recording in the read-only directory reads a file the pull request "
          "changes is still selected",
          selection_line(reads_the_change) == store_reason, selection_line(reads_the_change))
    check("a head test run that runs the suite writes nothing in the directory it reads "
          "read-only either",
          directory_contents(after_merge) == before)

    no_store_recording = scratch.run(a_checkout, since=m1, store="empty-store",
                                     save_to="pr-a-recordings", read_only="after-merge")
    check("a suite with no recording in the store is left out by its matching recording in "
          "the read-only directory",
          selection_line(no_store_recording).startswith(
              f"NOT SELECTED {SUITE}: its recordings in {where}, which this run only reads, "
              f"leave it out: a passing recording of "), selection_line(no_store_recording))

    suite_changed_checkout, _ = scratch.worktree("pr-suite-changed", m1, {
        SUITE: SUITE_BODY + "# changed\n"})
    plant(where, {**matching, "reads": {**matching["reads"], SUITE: git(
        suite_changed_checkout, "rev-parse", f"HEAD:{SUITE}")}})
    suite_changed = scratch.run(suite_changed_checkout, since=m1, store="empty-store",
                                save_to="pr-suite-changed-recordings", read_only="after-merge")
    shutil.rmtree(runner.suite_recordings_directory(where, SUITE))
    plant(where, matching)
    check("a suite whose own file differs stays selected, though the store holds no recording "
          "and the read-only directory holds a passing one that matches the checkout",
          selection_line(suite_changed) == f"SELECTED {SUITE}: the suite itself differs",
          selection_line(suite_changed))
    before = directory_contents(after_merge)

    strace_store = runner.recordings_directory_for(scratch.root / "strace-store", scratch.repo)
    strace_store.mkdir(parents=True)
    plant(strace_store, {**matching, "reads": {**matching["reads"], "unread.txt": "0" * 40}})
    primary_shows_it = scratch.run(a_checkout, since=m1, store="strace-store",
                                   save_to="pr-a-recordings", read_only="after-merge")
    check("a suite whose store recording reads a file the pull request changes stays "
          "selected, though its recording in the read-only directory lacks that file and "
          "would leave it out",
          selection_line(primary_shows_it) == f"SELECTED {SUITE}: none of its 1 recordings "
          f"matches the checkout; the newest: it read another copy of unread.txt than the "
          f"checkout holds", selection_line(primary_shows_it))

    for name, changes in (("of a run that failed", {"exit": 1}),
                          ("of a run that skipped a case without the mark", {"skipped_cases": 1}),
                          ("of an older format",
                           {"format": runner.RECORDED_INPUTS_FORMAT_VERSION - 1})):
        unsettled_store = runner.recordings_directory_for(scratch.root / "unsettled-store",
                                                          scratch.repo)
        unsettled_store.mkdir(parents=True, exist_ok=True)
        shutil.rmtree(runner.suite_recordings_directory(unsettled_store, SUITE),
                      ignore_errors=True)
        plant(unsettled_store, {**matching, **changes})
        result = scratch.run(a_checkout, since=m1, store="unsettled-store",
                             save_to="pr-a-recordings", read_only="after-merge")
        check(f"a suite whose store recording is {name} is left out by its matching recording "
              f"in the read-only directory, as the --help text says",
              selection_line(result).startswith(
                  f"NOT SELECTED {SUITE}: its recordings in {where}, which this run only reads, "
                  f"leave it out: a passing recording of "), selection_line(result))

    store_recordings = runner.recordings_directory_for(scratch.root / "store", scratch.repo)
    store_recordings.mkdir(parents=True, exist_ok=True)
    real_blob_hashes = runner.blob_hashes
    hash_batches = []

    def blob_hashes_counted(top, paths):
        hash_batches.append(paths)
        return real_blob_hashes(top, paths)

    # Each store's recording reads a file the other's does not: second.txt only the store's,
    # unread.txt only the read-only directory's.
    unreadable = a_checkout / "unread.txt"
    shutil.rmtree(runner.suite_recordings_directory(where, SUITE))
    read_only_reads = {path: blob for path, blob in matching["reads"].items()
                       if path != "second.txt"}
    plant(where, {**matching, "reads": {**read_only_reads,
                                        "unread.txt": git(a_checkout, "hash-object",
                                                          "unread.txt")}})
    store_suite_recordings = runner.recordings_of_suite_newest_first(store_recordings, SUITE)
    read_only_suite_recordings = runner.recordings_of_suite_newest_first(where, SUITE)
    both_stores_reads = {path for recording in store_suite_recordings
                         + read_only_suite_recordings for path in recording["reads"]}
    real_read_bytes = pathlib.Path.read_bytes
    refused_reads = []

    def read_bytes_refusing_unreadable(path):
        if pathlib.Path(path) == unreadable:
            refused_reads.append(str(path))
            raise PermissionError(13, "Permission denied", str(path))
        return real_read_bytes(path)

    pathlib.Path.read_bytes = read_bytes_refusing_unreadable
    runner.blob_hashes = blob_hashes_counted
    try:
        selection = runner.suites_selected_since(
            a_checkout, [SUITE], {SUITE: store_suite_recordings}, m1,
            runner.files_that_differ_since(a_checkout, m1), {},
            [(where, {SUITE: read_only_suite_recordings}, "which this run only reads")])
    finally:
        runner.blob_hashes = real_blob_hashes
        pathlib.Path.read_bytes = real_read_bytes
        shutil.rmtree(runner.suite_recordings_directory(where, SUITE))
        plant(where, matching)
    check("each store's recording reads a file the other's does not",
          "second.txt" in {path for recording in store_suite_recordings
                           for path in recording["reads"]}
          and "second.txt" not in read_only_reads,
          (store_suite_recordings, read_only_reads))
    check("when the test runner cannot read an input only the read-only recording read, the "
          "suite stays selected for the store's reason, and both stores' inputs are hashed in "
          "one pass",
          refused_reads == [str(unreadable)] and len(hash_batches) == 1
          and set(hash_batches[0]) == both_stores_reads
          and selection == [(SUITE, True, store_reason[len(f"SELECTED {SUITE}: "):])],
          (refused_reads, hash_batches, both_stores_reads, selection))

    for name, read_only, save_to, extra in (
            ("where it saves recordings", "store", None, ()),
            ("where it saves the lists of files only strace saw", "strace-lists",
             "pr-a-recordings", ("--record-inputs-with-strace",))):
        written_to = runner.recordings_directory_for(scratch.root / read_only, scratch.repo)
        written_to.mkdir(parents=True, exist_ok=True)
        before_refusal = directory_contents(scratch.root / read_only)
        refused = scratch.run(a_checkout, since=m1, save_to=save_to, read_only=read_only,
                              extra=extra, driver=STRACE_USABLE_DRIVER)
        check(f"a run given as its read-only directory the directory {name} refuses, exit 2, "
              f"says so and how to run again, and writes nothing there",
              refused.returncode == 2
              and f"{scratch.root / read_only}, but as given it would also write to that "
                  f"directory" in refused.stderr
              and "run the same command again with --" in refused.stderr
              and directory_contents(scratch.root / read_only) == before_refusal,
              (refused.returncode, refused.stderr))
    both = scratch.run(a_checkout, since=m1, read_only="store", driver=STRACE_USABLE_DRIVER,
                       extra=("--record-inputs-with-strace",
                              "--suite-files-only-strace-saw-lists-directory",
                              str(scratch.root / "store")))
    check("a run that would write both its recordings and its strace lists to its read-only "
          "directory names both, and both flags to add, in one refusal",
          both.returncode == 2
          and "with --save-recorded-inputs-to-directory <directory> added and "
              "--suite-files-only-strace-saw-lists-directory <directory> changed"
              in both.stderr,
          both.stderr)
    unchanged = scratch.run(a_checkout, since=m1, read_only="store",
                            extra=("--leave-recorded-inputs-and-failure-history-unchanged",))
    check("a run that writes no recordings may read the directory it selects by as its "
          "read-only directory",
          unchanged.returncode == 0, unchanged.stdout[-500:] + unchanged.stderr)

    not_matching = runner.recordings_directory_for(scratch.root / "not-matching", scratch.repo)
    not_matching.mkdir(parents=True)
    for name, changes in (
            ("made on another tree", {"reads": {**matching["reads"], "second.txt": "0" * 40}}),
            ("of a run that failed", {"exit": 1}),
            ("of a run that skipped a case without the mark", {"skipped_cases": 1})):
        shutil.rmtree(runner.suite_recordings_directory(not_matching, SUITE),
                      ignore_errors=True)
        plant(not_matching, {**matching, **changes})
        result = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings",
                             read_only="not-matching")
        check(f"a recording in the read-only directory {name} leaves the suite selected, for "
              f"the store's reason",
              selection_line(result) == store_reason, selection_line(result))

    for name, read_only, driver, refusal in (
            ("missing", "no-such-directory", None, ""),
            ("unreadable", "after-merge",
             LISTING_REFUSED_UNDER_DIRECTORY_DRIVER_TEMPLATE.replace("UNREADABLE", repr(str(where))),
             "injected listing refusal: ")):
        result = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings",
                             read_only=read_only, driver=driver)
        check(f"a read-only directory that is {name} leaves the selection as the store makes "
              f"it, and the run passes",
              selection_line(result) == store_reason and result.returncode == 0
              and refusal in result.stderr,
              selection_line(result) + result.stderr)
    check("a missing read-only directory is not made",
          not (scratch.root / "no-such-directory").exists())

    for read_only, holds in (("store", "an outdated recording"),
                             ("after-merge", "a matching recording")):
        store_matches = scratch.run(merge_commit_checkout, since=m1, store="after-merge",
                                    save_to="unread-recordings", read_only=read_only)
        check(f"a suite whose store recording matches is left out by the store's recording "
              f"when the read-only directory holds {holds}",
              selection_line(store_matches).startswith(f"NOT SELECTED {SUITE}: a passing recording of "),
              selection_line(store_matches))



def read_only_directory_overlap_is_judged_by_the_directory_and_by_what_this_run_writes():
    """The overlap check compares directories, not their spellings, and counts the strace
    lists only when this run writes them."""
    scratch = Scratch()
    m1 = commit(scratch.repo, {"first.txt": "1\n"}, "M1")
    a_checkout, _ = scratch.worktree("pr-a", m1, {"unread.txt": "a\n"})
    for save_to, name, extra, driver in (
            ("pr-a-recordings-without-strace", "--record-inputs-with-strace is not given", (),
             None),
            ("pr-a-recordings-strace-unusable", "strace cannot be used",
             ("--record-inputs-with-strace",), STRACE_UNUSABLE_DRIVER)):
        result = scratch.run(a_checkout, since=m1, save_to=save_to,
                             read_only="strace-lists", extra=extra, driver=driver)
        check(f"a run whose read-only directory is its strace-lists directory is not refused "
              f"when {name}",
              result.returncode == 0 and "would also write to" not in result.stderr
              and scratch.recording(save_to) is not None
              and not [path for path in (scratch.root / "strace-lists").rglob("*")
                       if path.is_file()],
              (result.returncode, result.stderr[-800:]))

    arguments = argparse.Namespace(leave_records_unchanged=False,
                                   save_recorded_inputs_to_directory=None,
                                   record_inputs_with_strace=False)
    store = scratch.root / "spelled" / "abc"
    store.mkdir(parents=True)
    (scratch.root / "link-to-spelled").symlink_to(scratch.root / "spelled")
    elsewhere = scratch.root / "elsewhere"
    for name, read_only, saved in (
            ("through a symlink", scratch.root / "link-to-spelled" / "abc", store),
            ("not yet made, through ..", scratch.root / "new" / "x" / ".." / "abc",
             scratch.root / "new" / "abc")):
        try:
            runner.refuse_read_only_recordings_directory_this_run_writes(
                read_only, saved, elsewhere, arguments, None)
            refused = False
        except runner.CouldNotRun:
            refused = True
        check(f"one directory named by two spellings, {name}, is refused", refused, name)

    def refused_as_one_directory(read_only, saved):
        try:
            runner.refuse_read_only_recordings_directory_this_run_writes(
                read_only, saved, elsewhere, arguments, None)
            return False
        except runner.CouldNotRun:
            return True

    # Injected: this suite also runs on the Mac, whose default volume ignores case, so the
    # swapped-case lookup fails there only by injection.
    real_samefile = pathlib.Path.samefile

    def on_case_sensitive_volume(path, other):
        if pathlib.Path(other).name == path.name.swapcase() != path.name:
            raise FileNotFoundError(other)
        return real_samefile(path, other)

    pathlib.Path.samefile = on_case_sensitive_volume
    try:
        refused = refused_as_one_directory(store / "MISSING", store / "missing")
    finally:
        pathlib.Path.samefile = real_samefile
    check("on a case-sensitive volume, two missing directories differing in case are not "
          "refused", not refused)

    # Injected: ned-box's volumes are case-sensitive. A symlink stands for the second spelling
    # of an existing directory, and resolve() keeps each spelling, as on a case-insensitive
    # volume, where the target's root-commit subdirectory does not exist yet.
    (scratch.root / "recordings-spelling-one").mkdir()
    (scratch.root / "recordings-spelling-two").symlink_to(scratch.root / "recordings-spelling-one")
    real_resolve = pathlib.Path.resolve
    pathlib.Path.resolve = lambda self, strict=False: pathlib.Path(os.path.abspath(self))
    try:
        refused = refused_as_one_directory(scratch.root / "recordings-spelling-two" / "abc",
                                           scratch.root / "recordings-spelling-one" / "abc")
    finally:
        pathlib.Path.resolve = real_resolve
    check("a missing directory under two spellings of one existing directory is refused", refused)

    # Injected: samefile() answers as a case-insensitive volume would, and still fails for a
    # path that does not exist.
    top = scratch.root.resolve()

    def on_case_insensitive_volume(path):
        return top / str(pathlib.Path(os.path.realpath(path)).relative_to(top)).lower()

    pathlib.Path.samefile = lambda self, other: real_samefile(
        on_case_insensitive_volume(self), on_case_insensitive_volume(other))
    try:
        refused = refused_as_one_directory(store / "ROOT", store / "root")
    finally:
        pathlib.Path.samefile = real_samefile
    check("on a case-insensitive volume, a missing directory spelled in two cases is refused",
          refused)


def head_test_run_leaves_out_what_an_earlier_head_test_run_of_the_pull_request_passed():
    """Main moves from M0 to M1, which changes a file the suite reads, so the store holds only
    the outdated recording made on M0. Pull request A, on M1, changes a file the suite does not
    read; its first head test run runs the suite and saves the passing recording apart."""
    scratch = Scratch()
    main_checkout, _ = scratch.worktree("main-at-m0", scratch.m0)
    scratch.run(main_checkout)
    m1 = commit(scratch.repo, {"first.txt": "1\n"}, "M1")
    a_checkout, _ = scratch.worktree("pr-a", m1, {"unread.txt": "a\n"})
    flag = "--also-leave-out-suites-whose-recorded-inputs-in-save-directory-match-checkout"
    store_reason = (f"SELECTED {SUITE}: none of its 1 recordings matches the checkout; the "
                    f"newest: it read another copy of first.txt than the checkout holds")
    first = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings")
    check("the pull request's first head test run runs the suite and saves its recording apart",
          selection_line(first) == store_reason and first.returncode == 0
          and scratch.recording("pr-a-recordings") is not None,
          selection_line(first) + first.stderr)

    again_without = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings")
    check("reproduced: without the flag, a second head test run of the pull request runs the "
          "suite its first one passed on the same files",
          selection_line(again_without) == store_reason, selection_line(again_without))

    saved_where = runner.recordings_directory_for(scratch.root / "pr-a-recordings",
                                                  scratch.repo)
    again = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings", extra=(flag,))
    check("with the flag, a second head test run of the pull request leaves out the suite its "
          "first one passed on the same files, and names the save directory",
          selection_line(again).startswith(
              f"NOT SELECTED {SUITE}: its recordings in {saved_where}, saved there before "
              f"this run started, leave it out: a passing recording of ") and again.returncode == 0,
          selection_line(again) + again.stderr)

    (scratch.root / "pr-a-empty").mkdir()
    for name, save_to in (("missing", "pr-a-missing"), ("empty", "pr-a-empty")):
        result = scratch.run(a_checkout, since=m1, save_to=save_to, extra=(flag,))
        check(f"with the flag, a save directory that is {name} leaves the selection as the "
              f"store makes it, and the run passes",
              selection_line(result) == store_reason and result.returncode == 0,
              selection_line(result) + result.stderr)

    no_save = scratch.run(a_checkout, since=m1, extra=(flag,))
    check("the flag without --save-recorded-inputs-to-directory is refused, exit 2",
          no_save.returncode == 2 and "--save-recorded-inputs-to-directory" in no_save.stderr,
          (no_save.returncode, no_save.stderr))

    merge_commit_checkout, _ = scratch.worktree("merge-commit", m1)
    scratch.run(merge_commit_checkout, since=scratch.m0, store="after-merge")
    after_merge_where = runner.recordings_directory_for(scratch.root / "after-merge",
                                                        scratch.repo)
    both = scratch.run(a_checkout, since=m1, save_to="pr-a-recordings",
                       read_only="after-merge", extra=(flag,))
    check("when both the read-only directory and the save directory would leave the suite "
          "out, the line names the read-only directory, which is judged first",
          selection_line(both).startswith(
              f"NOT SELECTED {SUITE}: its recordings in {after_merge_where}, which this run "
              f"only reads, leave it out: "), selection_line(both))


def main():
    head_test_runs_while_the_after_merge_test_run_runs()
    read_only_directory_overlap_is_judged_by_the_directory_and_by_what_this_run_writes()
    head_test_run_leaves_out_what_an_earlier_head_test_run_of_the_pull_request_passed()

    result, scratch, _ = x_merges_then_z_and_a_are_tested(save_apart=False)
    check("when every head test run saves into the store, a pull request built on the older "
          "main adds its recording beside the merged pull request's, so the next run on main "
          "leaves the suite out by the merged pull request's",
          selection_line(result).startswith(f"NOT SELECTED {SUITE}: a passing recording of ")
          and len(runner.recordings_of_suite_newest_first(
              next((scratch.root / "store").glob("*/")), SUITE)) == 3, selection_line(result))

    result, scratch, adopted = x_merges_then_z_and_a_are_tested(save_apart=True)
    check("when head test runs save apart and the merge adopts the recordings that match "
          "it, the next run on main leaves the suite out",
          selection_line(result).startswith(f"NOT SELECTED {SUITE}: a passing recording of ")
          and result.returncode == 0, selection_line(result))
    check("the merge adopts the merged pull request's recording, from its own directory",
          adopted == [(SUITE, runner.recordings_directory_for(
              scratch.root / "pr-x-recordings", scratch.repo))], adopted)
    z_recording = scratch.recording("pr-z-recordings")
    check("the unmerged pull request's run saved its recording in its own directory, not "
          "in the store",
          z_recording is not None
          and z_recording["reads"]["second.txt"] != scratch.recording("store")["reads"][
              "second.txt"], (z_recording, scratch.recording("store")))

    scratch = Scratch()
    main_checkout, _ = scratch.worktree("main-at-m0", scratch.m0)
    scratch.run(main_checkout, store="after-merge-store")
    x_checkout, x_head = scratch.worktree("pr-x", scratch.m0, {"first.txt": "x\n"})
    scratch.run(x_checkout, since=scratch.m0, save_to="pr-x-recordings")
    git(scratch.repo, "merge", "-q", "--no-ff", "-m", "merge X", x_head)
    merge_commit_checkout, _ = scratch.worktree("merge-commit", git(scratch.repo, "rev-parse",
                                                                    "HEAD"))
    runner.adopt_passing_recordings_that_match_the_checkout(
        merge_commit_checkout, scratch.root / "store", [scratch.root / "pr-x-recordings"])
    adopted_again = runner.adopt_passing_recordings_that_match_the_checkout(
        merge_commit_checkout, scratch.root / "store", [scratch.root / "pr-x-recordings"])
    check("a suite whose recording where adoption saves already matches adopts none of the "
          "matching recordings under the other directories",
          adopted_again == [], adopted_again)
    real_load_recordings = runner.recordings_of_suite_newest_first
    loads = []

    def load_recordings_first_finding_none(directory, suite):
        # As when another run saves a recording between adoption's two listings of one directory.
        loads.append(directory)
        return [] if len(loads) == 1 else real_load_recordings(directory, suite)

    runner.recordings_of_suite_newest_first = load_recordings_first_finding_none
    try:
        adopted_from_itself = runner.adopt_passing_recordings_that_match_the_checkout(
            merge_commit_checkout, scratch.root / "store", [scratch.root / "store"])
    finally:
        runner.recordings_of_suite_newest_first = real_load_recordings
    check("a matching recording under a directory that names the one adoption saves into is "
          "not adopted into it from itself",
          adopted_from_itself == [] and len(loads) == 2, (adopted_from_itself, loads))
    # Saving apart, so this run's own recording cannot answer the next run in place of adoption.
    before = scratch.run(merge_commit_checkout, since=x_head, store="after-merge-store",
                         save_to="unread-recordings")
    check("reproduced: the after-merge test run, selecting since the tree X's head test run "
          "passed on, selects the suite because its own store's recording is stale",
          selection_line(before) == (
              f"SELECTED {SUITE}: none of its 1 recordings matches the checkout; the newest: it "
              f"read another copy of first.txt than the checkout holds"), selection_line(before))
    adopted = runner.adopt_passing_recordings_that_match_the_checkout(
        merge_commit_checkout, scratch.root / "after-merge-store", [scratch.root / "store"])
    after = scratch.run(merge_commit_checkout, since=x_head, store="after-merge-store")
    check("once the store's recording that matches the merge commit is adopted into the "
          "after-merge test run's store, that run leaves the suite out",
          len(adopted) == 1 and selection_line(after).startswith(f"NOT SELECTED {SUITE}: a passing recording of ")
          and after.returncode == 0, (adopted, selection_line(after)))
    since_m0 = scratch.run(merge_commit_checkout, since=scratch.m0, store="after-merge-store")
    check("a suite whose adopted passing recording matches the merge commit is left out even "
          "when a file it reads differs since the commit the run selects since, since that "
          "recording read the merge commit's copy",
          selection_line(since_m0).startswith(f"NOT SELECTED {SUITE}: a passing recording of "),
          selection_line(since_m0))

    scratch = Scratch()
    main_checkout, _ = scratch.worktree("main-at-m0", scratch.m0)
    scratch.run(main_checkout)
    in_store = scratch.recording("store")
    z_checkout, _ = scratch.worktree("pr-z", scratch.m0, {"second.txt": "z\n"})
    scratch.run(z_checkout, since=scratch.m0, save_to="pr-z-recordings")
    adopted = runner.adopt_passing_recordings_that_match_the_checkout(
        main_checkout, scratch.root / "store", [scratch.root / "pr-z-recordings"])
    check("a recording made on a tree whose files the checkout does not hold is not adopted, "
          "and the store's own matching one is kept",
          adopted == [] and scratch.recording("store") == in_store, adopted)

    failing_checkout, _ = scratch.worktree("pr-fails", scratch.m0, {
        SUITE: SUITE_BODY + "raise SystemExit(1)\n"})
    scratch.run(failing_checkout, since=scratch.m0, save_to="pr-fails-recordings")
    (scratch.root / "empty-store").mkdir()
    adopted = runner.adopt_passing_recordings_that_match_the_checkout(
        failing_checkout, scratch.root / "empty-store", [scratch.root / "pr-fails-recordings"])
    check("a recording of a run that failed is not adopted, even on its own tree",
          scratch.recording("pr-fails-recordings")["exit"] == 1 and adopted == [], adopted)

    # One name sorts before "store" and one after, since the runner compares the two paths.
    for save_to in ("read-only-recordings", "unwritable-recordings"):
        scratch.run(main_checkout, save_to=save_to)
        saved_apart = runner.suite_recordings_directory(
            next((scratch.root / save_to).glob("*")), SUITE)
        earlier = next(saved_apart.glob("*.json"))
        store_before = scratch.recording("store")
        result = scratch.run(main_checkout, save_to=save_to,
                             driver=WRITES_REFUSED_UNDER_DIRECTORY_DRIVER_TEMPLATE.replace(
                                 "UNWRITABLE", repr(str(saved_apart))))
        check(f"a recording that cannot be saved apart, in {save_to}, leaves the store as it "
              f"was, and says the earlier recording where saves go could not be removed either",
              "injected creation refusal: " in result.stderr
              and "injected removal refusal: " in result.stderr
              and f"inputs of {SUITE} not recorded: " in result.stdout
              and f"Its earlier recordings on this checkout could not all be removed: {earlier} "
                  f"could not be removed: " in result.stdout
              and "Delete them before the next run" in result.stdout
              and scratch.recording("store") == store_before, result.stdout + result.stderr)

    result = scratch.run(main_checkout, save_to="store",
                         driver=SAVE_FAILS_AFTER_ANOTHER_RUN_SAVES_DRIVER)
    check("when the save directory given is the recordings directory, a failed save keeps the "
          "recording another run saved after this run read it",
          f"inputs of {SUITE} not recorded: injected save failure. Another run saved over 1 of "
          f"them while this one ran; those are kept" in result.stdout
          and scratch.recording("store") is not None, result.stdout + result.stderr)

    result = scratch.run(main_checkout, save_to="store", driver=REMOVAL_AFTER_SAVE_FAILS_DRIVER)
    check("a save whose removal of another recording fails reports it, and the inputs stay "
          "recorded",
          f"inputs of {SUITE} recorded, but injected: an older recording could not be removed."
          in result.stdout and f"inputs of {SUITE} not recorded" not in result.stdout,
          result.stdout + result.stderr)
    result = scratch.run(main_checkout, save_to="store", driver=SAVE_AND_REMOVAL_FAIL_DRIVER)
    check("a failed save whose removal of the recordings on its checkout cannot start says so "
          "and that they must be deleted",
          f"inputs of {SUITE} not recorded: injected save failure. Its earlier recordings on this "
          f"checkout could not all be removed: its recordings in " in result.stdout
          and "could not be checked: injected lock failure" in result.stdout,
          result.stdout + result.stderr)

    # Adoption copies the one recording that leaves the suite out, and saves it as a run does.
    source = runner.recordings_directory_for(scratch.root / "source-store", scratch.repo)
    into = runner.recordings_directory_for(scratch.root / "into-store", scratch.repo)
    scratch.run(main_checkout, store="source-store")
    newest_passing = scratch.recording("source-store")
    older_passing = {**newest_passing, "recorded_at": "2026-01-01T00:00:00Z",
                     "looked_for": {"never-there.txt": False}}
    plant(source, older_passing)
    plant(into, {**newest_passing, "exit": 1})
    plant(into, {**newest_passing, "reads": {**newest_passing["reads"], "first.txt": "0" * 40}})
    adopted = runner.adopt_passing_recordings_that_match_the_checkout(
        main_checkout, scratch.root / "into-store", [scratch.root / "source-store"])
    in_into = runner.recordings_of_suite_newest_first(into, SUITE)
    check("adoption copies only the newest passing recording that leaves the suite out, which "
          "replaces a matching recording of a failed run and keeps one on other inputs",
          adopted == [(SUITE, source)] and len(in_into) == 2
          and newest_passing in in_into and {**newest_passing, "exit": 1} not in in_into,
          (adopted, in_into))
    real_removal = runner.remove_other_recordings_matching_the_checkout_then_the_oldest
    runner.remove_other_recordings_matching_the_checkout_then_the_oldest = (
        lambda directory, saved, checkout: ["injected: could not be removed"])
    try:
        shutil.rmtree(runner.suite_recordings_directory(into, SUITE))
        runner.adopt_passing_recordings_that_match_the_checkout(
            main_checkout, scratch.root / "into-store", [scratch.root / "source-store"])
        raised = None
    except OSError as error:
        raised = str(error)
    finally:
        runner.remove_other_recordings_matching_the_checkout_then_the_oldest = real_removal
    check("adoption that cannot remove a recording after a copy raises once every suite is "
          "done, naming what it adopted and what it could not remove",
          raised == f"1 recordings were adopted into {into}, but injected: could not be removed"
          and runner.recordings_of_suite_newest_first(into, SUITE) == [newest_passing], raised)

    no_suites = scratch.root / "no-suites"
    no_suites.mkdir()
    git(no_suites, "init", "-q")
    commit(no_suites, {"README": "no suites\n"}, "no suites")
    check("a checkout with no suite adopts nothing",
          runner.adopt_passing_recordings_that_match_the_checkout(
              no_suites, scratch.root / "store", [scratch.root / "pr-z-recordings"]) == [])

    real_git = runner.git
    for exit_code, how, stderr, error in (
            (128, "exits 128", "fatal: injected\nmore\n", ": fatal: injected"),
            (-9, "is killed by a signal", "fatal: injected\n", ": fatal: injected"),
            (-9, "is killed by a signal printing nothing", "", ": git printed no error")):

        def git_whose_ls_files_fails(checkout, *arguments, exit_code=exit_code, stderr=stderr):
            # Only the listing of suites, so a later git ls-files cannot raise in its place.
            if arguments[:1] == ("ls-files",) and runner.TEST_SUITE_PATHSPEC in arguments:
                return subprocess.CompletedProcess(arguments, exit_code, "", stderr)
            return real_git(checkout, *arguments)

        runner.git = git_whose_ls_files_fails
        try:
            runner.adopt_passing_recordings_that_match_the_checkout(
                main_checkout, scratch.root / "store", [scratch.root / "pr-z-recordings"])
            refused = None
        except runner.CouldNotRun as refusal:
            refused = str(refusal)
        finally:
            runner.git = real_git
        check(f"a git ls-files of the suites that {how} is refused with git's first error line, "
              f"or with words saying git printed none",
              refused is not None and refused.startswith("git ls-files failed in ")
              and refused.endswith(error), refused)

    no_commit = scratch.root / "no-commit"
    no_commit.mkdir()
    git(no_commit, "init", "-q")
    (no_commit / SUITE).write_text(SUITE_BODY)
    git(no_commit, "add", SUITE)
    for checkout, how, rev_parse_head_fails_from_call, expected in (
            (no_commit, "a branch with no commit yet", None,
             f"{no_commit} is at no commit, so no recording can be compared with the checkout's commit"),
            (main_checkout, "a git rev-parse HEAD that fails after the recordings directory "
             "was named", 2,
             f"{main_checkout} is at commit unknown (git rev-parse HEAD exited 128: "
             f"fatal: injected), so no recording can be compared with the checkout's commit")):
        calls = []

        def git_recording_calls(checkout, *arguments, fails_from=rev_parse_head_fails_from_call):
            calls.append(arguments)
            rev_parse_head_calls = sum(call[:1] == ("rev-parse",) and "HEAD" in call
                                       for call in calls)
            if (fails_from is not None and arguments[:1] == ("rev-parse",) and "HEAD" in arguments
                    and rev_parse_head_calls >= fails_from):
                return subprocess.CompletedProcess(arguments, 128, "", "fatal: injected\n")
            return real_git(checkout, *arguments)

        runner.git = git_recording_calls
        try:
            runner.adopt_passing_recordings_that_match_the_checkout(
                checkout, scratch.root / "store", [])
            refused = None
        except runner.CouldNotRun as refusal:
            refused = str(refusal)
        finally:
            runner.git = real_git
        check(f"on {how}, adoption is refused with the words a report gives for the commit, "
              f"before any git call is given those words as a commit",
              refused == expected and not any(call[:1] == ("ls-tree",) for call in calls),
              f"{refused}\n{calls}")

    not_a_repository = scratch.root / "not-a-repository"
    not_a_repository.mkdir()
    try:
        runner.adopt_passing_recordings_that_match_the_checkout(
            not_a_repository, scratch.root / "store", [])
        refused = None
    except runner.CouldNotRun as refusal:
        refused = str(refusal)
    check("a directory git cannot list is refused with git's error",
          refused is not None and "git" in refused, refused)

    print()
    if failures:
        print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
        return 1
    print("all cases passed")
    return 0


if __name__ == "__main__":
    try:
        exit_code = main()
    finally:
        for directory in scratch_directories:
            shutil.rmtree(directory, ignore_errors=True)
    sys.exit(exit_code)
