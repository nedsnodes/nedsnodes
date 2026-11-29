---
issue: "[`scripts/find-deleted-path-across-backups.py` accepts a path the system refuses: one through a `..` out of a directory the caller cannot enter, or through a symlink to a regular file](https://github.com/nedsnodes/nedsnodes/issues/5483)"
---

# `scripts/find-deleted-path-across-backups.py` accepts a path the system refuses: one through a `..` out of a directory the caller cannot enter, or through a symlink to a regular file

## Reproduction: a `..` out of a directory the caller cannot enter

This was run on ned-box on 2026-11-28, as the user `nedlern` (uid 1000, not root), with Python 3.14.4, against main at commit `b358857882f0`, and again on 2026-11-29 against main at commit `d9e9ab607e91`, with the same result. `<checkout>` below is a checkout of either commit.

1. In an empty scratch directory, make a directory `locked` and run `chmod 000 locked`, so the caller cannot enter it. Make a file `copy.md`, and a file `x.md` holding `keep`.
2. `python3 -c "import os; os.stat('./locked/..')"` raises `PermissionError: [Errno 13] Permission denied: './locked/..'`, and `touch ./locked/../y` fails with `Permission denied`. The system refuses every path that runs through `locked`.
3. From the scratch directory, run `python3 <checkout>/scripts/find-deleted-path-across-backups.py ./locked/../x.md --restore copy.md`. It prints `restored copy.md to <scratch>/x.md` and exits 0, and `x.md` now holds the contents of `copy.md`: the file that was there is replaced.

The restore in step 3 gave the same result on 2026-11-29 at `9426a38e51cf`.

The same command, run with the program from the head of pull request [Locator resolves ".." after following symlinks, sharing one function with the backup finder](https://github.com/nedsnodes/nedsnodes/pull/5377) at commit `8b76986bfdaf`, and from the head of pull request [find-deleted-path-across-backups: refuse a path the system cannot reach, and name the spelling a symlink hides](https://github.com/nedsnodes/nedsnodes/pull/5344) at commit `542a386d0ed2`, also printed `restored copy.md to <scratch>/x.md` and exited 0. Neither pull request fixes this case. Pull request 5344 has since merged, as `66abc907142f`, and the run on `d9e9ab607e91` above includes it.

A Codex review of pull request 5344 found the defect first, as its finding `0020320a3026`, in merge-lane-1's round 1 review of that pull request: [its inline comment](https://github.com/nedsnodes/nedsnodes/pull/5344#discussion_r4728147165) reports the same reproduction from `/var/lib`, with `./private/..`.

## Reproduction: a symlink to a regular file

This was run on ned-box on 2026-11-29 with Python 3.14.4, against main at commit `9426a38e51cf`, which includes pull request [find-deleted-path-across-backups: the spelling as written is searched as the run says, once per version](https://github.com/nedsnodes/nedsnodes/pull/5546). The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/backup-finder-symlink-to-regular-file-and-symlink-leaving-repo-repro/repro.py`, run as `python3 <script> <checkout>`; its output beside it is `output-main-9426a38e5.txt`, where this case is the part headed `== 1`. Everything below happens in a git repository where `dir/old.md` was committed while `dir` was a directory. `dir` is now a regular file, and `fl` is a symlink to `dir`.

1. `os.stat('./fl/old.md')` raises `NotADirectoryError`: the system refuses the path.
2. A search for `./fl/old.md` prints that `./fl/old.md` "runs through a symlink, so every surface searches dir/old.md, where the symlink leads now". Git reports `FOUND` for `dir/old.md`, the run copies it, and the exit code is 0. No commit ever held `fl/old.md`, and `fl` leads to a file, so no file can lie at `dir/old.md`, the place that line names.
3. `--restore` to `./fl/old.md` is not refused as a path the system cannot reach. It prints `could NOT restore … to …/dir/old.md — FileExistsError` and exits 1. It writes nothing, and `dir` is left as it was.
4. For `./fl/sub/old.md`, one component deeper, the program does see that the system refuses the path. The search says so, naming `dir` as "Not a directory", and searches `fl/sub/old.md` as written. So the program already handles a path through a file, except when the file is the path's own parent directory.

On main at commit `43487ef33680`, before pull request 5546 merged, steps 1 to 3 gave the same results, and the search in step 4 exited 2; that output is `output-main-43487ef33.txt`.

A Codex review of pull request 5546 found this case, as its finding `3d1e111f5ae6`: [its inline comment](https://github.com/nedsnodes/nedsnodes/pull/5546#discussion_r4731147743).

## What is wrong

Both cases have one root cause: `_placed_as_the_system_places_it` takes the result of `os.path.realpath` on the path's parent directory without having the system check that this parent is a directory the caller can pass through.

`--restore` resolves the path it is given to the file it will write with `_plain_path_from_cited_query` in `scripts/find-deleted-path-across-backups.py`. For a path relative to the current directory that opens with `./` or `../` or holds a `..`, that function returns `_placed_as_the_system_places_it(os.path.join(cwd, path))`. `_placed_as_the_system_places_it` calls `os.path.realpath`, with `strict=os.path.ALLOW_MISSING`, on the path's directory. `realpath` checks with `lstat` whether `locked` is a symlink, which needs no permission to enter `locked`; it finds that it is not, and then removes `locked` and the `..` after it as text. It never enters `locked`, so it never meets the permission error the system meets. `strict=True` would not refuse this path either: on this fixture, `os.path.realpath('./locked/..', strict=...)` returned the scratch directory with no error for `strict=True` and for `strict=os.path.ALLOW_MISSING`.

The restore then writes to the path `realpath` returned and reports success. The search mode resolves its path with the same function, so a search for `./locked/../x.md` looks for `./x.md` (read from the code, not run).

Issue [The file locator collapses `..` before following symlinks, so it and its backup search look for a cited path in the wrong directory](https://github.com/nedsnodes/nedsnodes/issues/5296) is a related but separate defect: there, `os.path.normpath` removes a `..` together with a symlink before it, without following the symlink. Pull request 5377, its fix, moves `_placed_as_the_system_places_it` into `scripts/locate-file-copies-across-machines.py` as `placed_as_the_system_places_it`, still built on `realpath`, so this defect moves with it.

For the symlink to a regular file, `realpath` is given `./fl` alone. A file is accepted as the last part of a path, so `realpath` returns `<repository>/dir`, and the function appends `old.md` to it. The comment above that code says that `ALLOW_MISSING` makes a directory on the way that is a file be refused. That is true of every part of the path but the parent directory itself.

## Why it matters

The restore writes a file at a path the system would have refused, replacing any file already there, and reports that the restore succeeded. The file that was replaced is lost unless a backup holds it, and the caller, who gave a path that cannot be reached, is told the restore worked instead of being told the path is wrong.

That harm is the first case's. In the second case nothing is lost: the restore fails and writes nothing, and the search names the path it searched. The harm is that the search reports, as a copy of the cited path, a file that the path could not name today, and calls that place "where the symlink leads now".

Neither failure has been seen in agents' real work; the only cases are the constructed ones above. For the second case this was searched on 2026-11-29: every `*.jsonl` changed in the last 30 days under ned-box's `~/.claude/projects` and under `nedlern@ned-box:/home/nedlern/nedsnodes-logs/agent-session-files-by-machine`, which also holds the Mac's agent-session files, for a line matching `runs through a symlink, so (every surface|this run) searches`. Every hit was a constructed layout from a review, a test or this reproduction, or program text.

The second case therefore proposes no guard of its own. It is a bug in how the program already handles a path the system refuses, and the check that the first case needs fixes it when the check is written as step 1 below says.

## Next action

1. Make `_placed_as_the_system_places_it` refuse, as the system refuses them, both a path whose `..` climbs out of a directory the system cannot enter and a path whose parent directory is a regular file or a symlink to one. After pull request 5377 merges, that function is `placed_as_the_system_places_it` in `scripts/locate-file-copies-across-machines.py`, so make the change there. One check that sees the error of both cases is to have the system resolve the parent directory as written, with a slash after it, as `os.path.join(parent, "")` gives it, before `realpath` runs. On the fixtures above, `os.stat('./locked/../')` raised `PermissionError` and `os.stat('./fl/')` raised `NotADirectoryError`, and `os.stat('./missing/')`, for a directory that does not exist, raised `FileNotFoundError`. Without the slash, `os.stat('./fl')` raised nothing, so that check would miss the second case. These results are in `stat-check-and-surfaces-given-output-main-9426a38e5.txt` beside the script named above, written by `stat-check-and-surfaces-given.py` there. Treat every error from that check as a refusal except `FileNotFoundError`, because `--restore` creates the missing parent directories of its path; a parent that is a symlink to nothing raises that error too, and is placed as it is today, which needs a test. On main the function already turns an `OSError` from `realpath` into `CitedQueryCannotBeTraversed`, a subclass of `CitedQueryCannotBePlaced`, whose message names the path and the directory the system refused, so only the check has to be added, inside the same `try`, unless the answer to the open question in step 2 needs the two kinds of refusal told apart.
2. What each caller does with that error, on main since pull request 5546:
   - `--restore` in `scripts/find-deleted-path-across-backups.py` exits 2 and writes nothing, for `./dir/old.md` too, which it fails to write today with exit code 1. It needs no change.
   - The search mode of that program searches the spelling as written, and says so. It needs no change for a path whose parent directory is a regular file or a symlink to one: `./dir/old.md`, which the check also refuses, is still searched as `dir/old.md`, where git rightly finds it today, and `./fl/old.md` is searched as `fl/old.md`.
   - `#open_question` For `./locked/../x.md` the program makes its spelling as written with `os.path.normpath`, which removes `locked/..` as text and leaves `./x.md`; that is also the path a search looks for today. Should the search mode search that path and say that `locked/..` was removed as text, or exit 2 and search nothing, as this GHI first asked? `CitedQueryCannotBeTraversed` carries every refusal, so exiting 2 here needs the two kinds of refusal told apart. A [review comment on pull request 5546](https://github.com/nedsnodes/nedsnodes/pull/5546#discussion_r4731147729) leaves the question to this GHI.
   - The locator, `scripts/locate-file-copies-across-machines.py`, which calls the function once pull request 5377 merges, reports it as it reports a query it cannot resolve, and searches nothing.
3. Add test cases to `scripts/find-deleted-path-across-backups-test.py`, where each case that uses `locked` is skipped when the test runs as root, since root can enter `locked`:
   - `--restore` on the reproduction above, with `locked` made by `chmod 000`: `x.md` is left as it was, the exit code is 2, and the message says "Permission denied" and names `locked`.
   - The search mode on `./locked/../x.md`: what the answer to the open question in step 2 says.
   - `--restore` on a path relative to the current directory with a `..`, whose parent directory does not exist yet: the file is created there and the exit code is 0, so a check that refuses every error, missing directories included, fails a test.
   - `--restore` on `./fl/old.md`, with `fl` a symlink to a regular file: the exit code is 2, the message says "Not a directory", and nothing is written.
   - The search mode on `./fl/old.md`: the program says the path is searched as written, git is asked for `fl/old.md`, and no line calls `dir/old.md` the place where the symlink leads.
   - The search mode on `./dir/old.md`, with `dir` a regular file and `dir/old.md` in git: git reports `FOUND` for it and the exit code is 0, as on main today.
   - A path whose parent directory is a symlink to nothing: it is placed where it is today, under the directory the symlink names.

   Build this after pull request 5377, which is open, has merged or closed. If it has merged, so that the locator calls the function, the same pull request as the fix also adds two cases to `scripts/locate-file-copies-across-machines-test.py`: the locator is given `./locked/../x.md` (skipped as root), and `./real/../fl/x.md`, because the locator calls the function only for a path that holds a `..`, with `real` a directory and `fl` a symlink to a regular file. Each reports the refusal and searches nothing.
