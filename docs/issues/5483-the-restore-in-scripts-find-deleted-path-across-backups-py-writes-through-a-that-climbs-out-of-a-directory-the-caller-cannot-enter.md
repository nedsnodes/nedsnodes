---
issue: "[The restore in `scripts/find-deleted-path-across-backups.py` writes through a `..` that climbs out of a directory the caller cannot enter](https://github.com/nedsnodes/nedsnodes/issues/5483)"
---

# The restore in `scripts/find-deleted-path-across-backups.py` writes through a `..` that climbs out of a directory the caller cannot enter

## Reproduction

This was run on ned-box on 2026-11-28, as the user `nedlern` (uid 1000, not root), with Python 3.14.4, against main at commit `b358857882f0`. `<checkout>` below is a checkout of that commit.

1. In an empty scratch directory, make a directory `locked` and run `chmod 000 locked`, so the caller cannot enter it. Make a file `copy.md`, and a file `x.md` holding `keep`.
2. `python3 -c "import os; os.stat('./locked/..')"` raises `PermissionError: [Errno 13] Permission denied: './locked/..'`, and `touch ./locked/../y` fails with `Permission denied`. The system refuses every path that runs through `locked`.
3. From the scratch directory, run `python3 <checkout>/scripts/find-deleted-path-across-backups.py ./locked/../x.md --restore copy.md`. It prints `restored copy.md to <scratch>/x.md` and exits 0, and `x.md` now holds the contents of `copy.md`: the file that was there is replaced.

The same command, run with the program from the head of pull request [Locator resolves ".." after following symlinks, sharing one function with the backup finder](https://github.com/nedsnodes/nedsnodes/pull/5377) at commit `8b76986bfdaf`, and from the head of pull request [find-deleted-path-across-backups: refuse a path the system cannot reach, and name the spelling a symlink hides](https://github.com/nedsnodes/nedsnodes/pull/5344) at commit `542a386d0ed2`, also printed `restored copy.md to <scratch>/x.md` and exited 0. Neither pull request fixes this case.

A Codex review of pull request 5344 found the defect first, as its finding `0020320a3026`, in merge-lane-1's round 1 review of that pull request: [its inline comment](https://github.com/nedsnodes/nedsnodes/pull/5344#discussion_r4728147165) reports the same reproduction from `/var/lib`, with `./private/..`.

## What is wrong

`--restore` resolves the path it is given to the file it will write with `_plain_path_from_cited_query`, at line 2603 of `scripts/find-deleted-path-across-backups.py` on main. For a path relative to the current directory that holds a `..`, that function returns `_placed_as_the_system_places_it(os.path.join(cwd, path))`, at line 749. `_placed_as_the_system_places_it`, at line 756, calls `os.path.realpath` on the path's directory. `realpath` checks with `lstat` whether `locked` is a symlink, which needs no permission to enter `locked`; it finds that it is not, and then removes `locked` and the `..` after it as text. It never enters `locked`, so it never meets the permission error the system meets. With `strict=True` and with `strict=os.path.ALLOW_MISSING` it does the same: on this fixture, `os.path.realpath('./locked/..', strict=...)` returned the scratch directory with no error for both. So pull request 5344's change to `strict=os.path.ALLOW_MISSING` does not refuse this path either.

The restore then writes to the path `realpath` returned, at line 2623, and reports success at line 2630. The search mode resolves its path with the same function, at line 2644, so a search for `./locked/../x.md` looks for `./x.md` (read from the code, not run).

Issue [The file locator collapses `..` before following symlinks, so it and its backup search look for a cited path in the wrong directory](https://github.com/nedsnodes/nedsnodes/issues/5296) is a related but separate defect: there, `os.path.normpath` removes a `..` together with a symlink before it, without following the symlink. Pull request 5377, its fix, moves `_placed_as_the_system_places_it` into `scripts/locate-file-copies-across-machines.py` as `placed_as_the_system_places_it`, still built on `realpath`, so this defect moves with it.

## Why it matters

The restore writes a file at a path the system would have refused, replacing any file already there, and reports that the restore succeeded. The file that was replaced is lost unless a backup holds it, and the caller, who gave a path that cannot be reached, is told the restore worked instead of being told the path is wrong.

The failure has not been seen in agents' real work; the only cases are the constructed ones above.

## Next action

1. Make `_placed_as_the_system_places_it` refuse a path whose `..` climbs out of a directory the system cannot enter, as the system refuses it. After pull request 5377 merges, that function is `placed_as_the_system_places_it` in `scripts/locate-file-copies-across-machines.py`, so make the change there. One check that sees the error is to have the system resolve the directory as written, before `realpath` runs: `os.stat('./locked/..')` raised `PermissionError` on the fixture above. Treat every error from that check as a refusal except `FileNotFoundError`, because `--restore` creates the missing parent directories of its path. The function raises an error that names the path and the directory it could not enter.
2. Every caller of the function turns that error into its own refusal and neither writes nor searches: `--restore` and the search mode of `scripts/find-deleted-path-across-backups.py` exit 2, as they do for the other paths they refuse, and the locator, `scripts/locate-file-copies-across-machines.py`, reports it as it reports a query it cannot resolve.
3. Add test cases to `scripts/find-deleted-path-across-backups-test.py`, each skipped when the test runs as root, since root can enter `locked`:
   - `--restore` on the reproduction above, with `locked` made by `chmod 000`: `x.md` is left as it was and the exit code is 2.
   - The search mode on `./locked/../x.md`: the exit code is 2 and nothing is searched.
   - `--restore` on a path relative to the current directory with a `..`, whose parent directory does not exist yet: the file is created there and the exit code is 0, so a check that refuses every error, missing directories included, fails a test.
