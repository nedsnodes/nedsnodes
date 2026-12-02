#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common.py.

Run: python3 nn-systems/general-tools/tests/saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common__test.py
Prints one line per case and exits non-zero if any case fails.
"""

import errno
import importlib.util
import os
import shlex
import shutil
import stat
import sys
import tempfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]

_spec = importlib.util.spec_from_file_location(
    "saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common",
    REPOSITORY_ROOT / "nn-systems" / "general-tools"
    / "saved_copy_put_back_at_path_staged_beside_and_swapped_in_whole__common.py")
put_back = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(put_back)

failures = 0


def check(name, condition, detail=None):
    global failures
    if condition:
        print(f"PASS  {name}")
    else:
        failures += 1
        print(f"FAIL  {name}: {detail!r}")


def raised_by(saved_copy, path):
    try:
        put_back.saved_copy_put_back_at_path(saved_copy, path, follow_symlink=True)
    except OSError as error:
        return error
    return None


def umask():
    current = os.umask(0)
    os.umask(current)
    return current


def names_in(directory):
    return sorted(entry.name for entry in Path(directory).iterdir())


def copy_then_fail(source, target, *rest):
    target.write(source.read(4))
    raise OSError(errno.ENOSPC, "No space left on device")


with tempfile.TemporaryDirectory() as scratch:
    scratch = Path(scratch)
    content = b"\xff\xfe not utf-8 \x00\n"
    copy = scratch / "found" / "only.md"
    copy.parent.mkdir()
    copy.write_bytes(content)

    path = scratch / "made" / "deeper" / "b.md"
    error = raised_by(copy, path)
    check("a copy given by its path is written to a new path, creating its missing directories",
          error is None and path.read_bytes() == content, error)
    check("a new file gets the mode open() would give it, not mkstemp's 0600",
          stat.S_IMODE(path.stat().st_mode) == 0o666 & ~umask(), oct(path.stat().st_mode))

    error = raised_by(b"from memory\n", path)
    check("a copy given as bytes replaces the file already there",
          error is None and path.read_bytes() == b"from memory\n", error)

    path.chmod(0o640)
    error = raised_by(copy, path)
    check("a replaced file keeps its mode",
          error is None and path.read_bytes() == content and stat.S_IMODE(path.stat().st_mode) == 0o640,
          (error, oct(path.stat().st_mode)))
    check("no temporary file is left beside a file put back", names_in(path.parent) == ["b.md"],
          names_in(path.parent))

    error = raised_by(scratch / "found" / "never-saved.md", scratch / "gone" / "d.md")
    check("a copy that does not exist raises FileNotFoundError and creates no directory",
          isinstance(error, FileNotFoundError) and not (scratch / "gone").exists(), error)

    (scratch / "a-file").write_bytes(b"not a directory\n")
    error = raised_by(copy, scratch / "a-file" / "e.md")
    check("a path whose parent is a file raises OSError and leaves the file as it was",
          isinstance(error, OSError) and (scratch / "a-file").read_bytes() == b"not a directory\n", error)

    symlink = scratch / "symlink-to-copy.md"
    symlink.symlink_to(copy)
    hard_link = scratch / "hard-link-to-copy.md"
    os.link(copy, hard_link)
    for name, same in (("the copy's own path", copy), ("a symlink to the copy", symlink),
                       ("a hard link to the copy", hard_link)):
        error = raised_by(copy, same)
        check("putting the copy back at %s raises SameFileError, says what to give instead, and leaves "
              "the copy whole" % name,
              isinstance(error, shutil.SameFileError)
              and "give the path of a saved copy that is a separate file" in str(error)
              and copy.read_bytes() == content, error)

    linked_target = scratch / "targets" / "real.md"
    linked_target.parent.mkdir()
    linked_target.write_bytes(b"before\n")
    linked_target.chmod(0o640)
    link = scratch / "links" / "link.md"
    link.parent.mkdir()
    link.symlink_to(linked_target)
    error = raised_by(copy, link)
    check("a path that is a symlink keeps the symlink and puts the copy into the file it points to, "
          "with that file's mode",
          error is None and link.is_symlink() and os.readlink(link) == str(linked_target)
          and linked_target.read_bytes() == content and stat.S_IMODE(linked_target.stat().st_mode) == 0o640
          and names_in(linked_target.parent) == ["real.md"], error)

    linked_target.write_bytes(b"before\n")
    error = None
    try:
        put_back.saved_copy_put_back_at_path(copy, link, follow_symlink=False)
    except OSError as raised:
        error = raised
    check("with follow_symlink=False, a symlink at the path is replaced by a regular file holding the copy, "
          "with a new file's mode, and the file it pointed to is left as it was",
          error is None and not link.is_symlink() and link.read_bytes() == content
          and stat.S_IMODE(link.stat().st_mode) == 0o666 & ~umask()
          and linked_target.read_bytes() == b"before\n" and names_in(link.parent) == ["link.md"], error)

    if os.geteuid() == 0:
        print("SKIP  a read-only file at the path is refused: root can write any file")
    else:
        read_only = scratch / "read only" / "r.md"
        read_only.parent.mkdir()
        read_only.write_bytes(b"kept\n")
        read_only.chmod(0o444)
        error = raised_by(copy, read_only)
        quoted = shlex.quote(str(read_only))
        check("a read-only file at a path holding a space raises PermissionError, says how to make it "
              "writable and then read-only again with the path quoted for the shell, and is left as it was",
              isinstance(error, PermissionError) and "chmod u+w %s," % quoted in str(error)
              and "chmod u-w %s " % quoted in str(error) and quoted != str(read_only)
              and read_only.read_bytes() == b"kept\n", error)

    long_name = "n" * 250 + ".md"
    long_path = scratch / "long" / long_name
    long_path.parent.mkdir()
    long_path.write_bytes(b"before\n")
    error = raised_by(copy, long_path)
    check("a file whose name is near the length limit is put back", error is None
          and long_path.read_bytes() == content and names_in(long_path.parent) == [long_name], error)

    existing = scratch / "kept" / "e.md"
    existing.parent.mkdir()
    existing.write_bytes(b"what was there before\n")
    fresh = scratch / "kept" / "new.md"
    real_copyfileobj = shutil.copyfileobj
    shutil.copyfileobj = copy_then_fail
    try:
        over_existing = raised_by(copy, existing)
        over_nothing = raised_by(copy, fresh)
    finally:
        shutil.copyfileobj = real_copyfileobj
    check("a write that fails partway raises its OSError and leaves the file already there as it was, "
          "with no temporary file beside it",
          isinstance(over_existing, OSError) and "No space left on device" in str(over_existing)
          and existing.read_bytes() == b"what was there before\n" and names_in(existing.parent) == ["e.md"],
          (over_existing, names_in(existing.parent)))
    check("a write to a new path that fails partway leaves nothing at the path",
          isinstance(over_nothing, OSError) and not fresh.exists(), over_nothing)

    real_copyfileobj, real_unlink = shutil.copyfileobj, os.unlink

    def unlink_fails(target, *rest, **keywords):
        raise PermissionError(errno.EACCES, "Permission denied")

    shutil.copyfileobj, os.unlink = copy_then_fail, unlink_fails
    try:
        left_behind = raised_by(copy, existing)
    finally:
        shutil.copyfileobj, os.unlink = real_copyfileobj, real_unlink
    staged = [name for name in names_in(existing.parent) if name.startswith(put_back.STAGED_FILE_PREFIX)]
    check("a failed write whose temporary file cannot be removed raises "
          "SavedCopyPutBackFailedWithStagedFileLeftBehind naming the "
          "write's error, the temporary file and the removal's error",
          isinstance(left_behind, put_back.SavedCopyPutBackFailedWithStagedFileLeftBehind) and len(staged) == 1
          and "No space left on device" in str(left_behind)
          and str(existing.parent / staged[0]) in str(left_behind)
          and "PermissionError" in str(left_behind) and "Permission denied" in str(left_behind)
          and existing.read_bytes() == b"what was there before\n",
          (left_behind, staged))
    for name in staged:
        (existing.parent / name).unlink()

    def unlink_finds_nothing(target, *rest, **keywords):
        real_unlink(target)
        raise FileNotFoundError(errno.ENOENT, "No such file or directory")

    shutil.copyfileobj, os.unlink = copy_then_fail, unlink_finds_nothing
    try:
        already_gone = raised_by(copy, existing)
    finally:
        shutil.copyfileobj, os.unlink = real_copyfileobj, real_unlink
    check("a failed write whose temporary file is already gone at cleanup raises the write's own OSError",
          isinstance(already_gone, OSError)
          and not isinstance(already_gone, put_back.SavedCopyPutBackFailedWithStagedFileLeftBehind)
          and "No space left on device" in str(already_gone) and names_in(existing.parent) == ["e.md"],
          (already_gone, names_in(existing.parent)))

    def copy_then_interrupt(source, target, *rest):
        target.write(source.read(4))
        raise KeyboardInterrupt

    def interrupted_by(unlink):
        shutil.copyfileobj, os.unlink = copy_then_interrupt, unlink
        try:
            put_back.saved_copy_put_back_at_path(copy, existing, follow_symlink=True)
        except KeyboardInterrupt as raised:
            return raised
        finally:
            shutil.copyfileobj, os.unlink = real_copyfileobj, real_unlink
        return None

    interrupted = interrupted_by(real_unlink)
    check("a write stopped by an exception that is not an OSError raises that exception, with no note and "
          "no temporary file beside the path",
          isinstance(interrupted, KeyboardInterrupt) and not getattr(interrupted, "__notes__", None)
          and names_in(existing.parent) == ["e.md"], (interrupted, names_in(existing.parent)))

    interrupted = interrupted_by(unlink_fails)
    staged = [name for name in names_in(existing.parent) if name.startswith(put_back.STAGED_FILE_PREFIX)]
    notes = " ".join(getattr(interrupted, "__notes__", None) or [])
    check("a write stopped by an exception that is not an OSError, whose temporary file cannot be removed, "
          "raises that exception with a note naming the temporary file and the removal's error",
          isinstance(interrupted, KeyboardInterrupt) and len(staged) == 1
          and str(existing.parent / staged[0]) in notes and "PermissionError" in notes
          and existing.read_bytes() == b"what was there before\n", (interrupted, notes, staged))
    for name in staged:
        (existing.parent / name).unlink()

    real_chmod = os.chmod
    chmodded = []

    def recording_chmod(target, *rest, **keywords):
        chmodded.append(str(target))
        real_chmod(target, *rest, **keywords)

    os.chmod = recording_chmod
    try:
        error = raised_by(copy, scratch / "kept" / "created.md")
    finally:
        os.chmod = real_chmod
    check("a new file takes its mode from its creation, so the umask and a directory's default ACL apply, "
          "and no chmod afterwards overrides them",
          error is None and chmodded == []
          and stat.S_IMODE((scratch / "kept" / "created.md").stat().st_mode) == 0o666 & ~umask(),
          (error, chmodded))

with tempfile.TemporaryDirectory() as scratch:
    path = Path(scratch) / "untouched.md"
    path.write_bytes(b"before\n")

    def type_error_from(*args, **kwargs):
        try:
            put_back.saved_copy_put_back_at_path(*args, **kwargs)
        except TypeError as raised:
            return raised
        return None

    left_out = type_error_from(b"copy\n", path)
    by_position = type_error_from(b"copy\n", path, False)
    check("a call that leaves out follow_symlink, or passes it by position, raises TypeError and writes nothing, "
          "so each caller must choose whether a symlink at the path is followed",
          left_out is not None and by_position is not None and path.read_bytes() == b"before\n"
          and names_in(scratch) == ["untouched.md"], (left_out, by_position))

print()
if failures:
    print(f"{failures} case(s) failed")
    sys.exit(1)
print("all cases passed")
