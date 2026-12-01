---
issue: "[Search git once, under the spelling as written, for a path inside `--repo` whose symlink leads outside it, in `scripts/find-deleted-path-across-backups.py`](https://github.com/nedsnodes/nedsnodes/issues/5722)"
---

# Search git once, under the spelling as written, for a path inside `--repo` whose symlink leads outside it, in `scripts/find-deleted-path-across-backups.py`

## What is wrong

`scripts/find-deleted-path-across-backups.py` looks for a deleted file in several places, which it calls surfaces: git, the git reflog, the agent transcripts, the log-store, Timeshift, local snapshots and Time Machine. For a path that runs through a symlink, it searches every surface once, and calls the path it searches "where the symlink leads now". This is the first pass. When the caller's own spelling is different and is inside the repository, it then searches git and the git reflog again for that spelling. This is the second pass.

The fault is in a path that is spelled inside the repository `--repo` names, but whose symlink leads outside that repository. An example is `<repo>/out/x.md`, where `<repo>/out` is a symlink to `<tmp>/elsewhere`. Two wrong things happen, both because the program's `main()` function gives git and the other surfaces one absolute path, which git cannot be asked for. That path is `<tmp>/elsewhere/x.md` when the caller typed `./out/x.md`, and the typed `<repo>/out/x.md` itself when the caller typed that:

1. The first pass asks git and the git reflog for a path outside the repository. They report `UNAVAILABLE`, with "is outside <repo>, so git was not asked for it". The second pass then searches git for `out/x.md`. The program still counts git as not searched: when no surface has the file, it prints "Could NOT search: git" and exits 3, the code for an incomplete search, although git was searched under the only spelling it could hold. When git does have the file, the program exits 0 but still prints "Could NOT search: git". This happens both for the absolute path and for `./out/x.md`.
2. For the absolute path only, the program says that "every surface searches <repo>/out/x.md, where the symlink leads now". That is untrue: the symlink leads to `<tmp>/elsewhere/x.md`, and `<repo>/out/x.md` is the path as typed. For `./out/x.md` the line rightly names `<tmp>/elsewhere/x.md`.

## Reproduction

Run on ned-box on 2026-11-29 with Python 3.14.4, against main at commit `9426a38e51cf`, which includes pull request [find-deleted-path-across-backups: the spelling as written is searched as the run says, once per version](https://github.com/nedsnodes/nedsnodes/pull/5546):

- `python3 <directory>/repro.py <checkout>`, where `<directory>` is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/backup-finder-symlink-to-regular-file-and-symlink-leaving-repo-repro/`. Its output is `output-main-9426a38e5.txt` there. This GHI's cases are the two parts headed `== 2`; the part headed `== 1` belongs to GHI 5483, linked at the end. The script skips every surface but git.
- `python3 <directory>/stat-check-and-surfaces-given.py <checkout>`, whose output is `stat-check-and-surfaces-given-output-main-9426a38e5.txt` there, records what `main()` gives `build_report`. For `<repo>/out/x.md` every surface is given `<repo>/out/x.md`; for `./out/x.md` every surface is given `<tmp>/elsewhere/x.md`.

With a repository whose git history holds only `other/y.md`, a search for `<repo>/out/x.md` printed:

```
git             UNAVAILABLE
    <repo>/out/x.md is outside <repo>, so git was not asked for it
...
git             NOT FOUND
    no ref in <repo> has ever contained a path matching 'out/x.md'

No surface that could be searched has it.
Could NOT search: git — see each one's line above; those are not 'not found'.
```

It exited 3. With `out/x.md` in git history from before `out` became a symlink, the second pass reported `FOUND` and the program exited 0, still with the "Could NOT search: git" line. `./out/x.md` gave the same two outcomes. On main at commit `43487ef33680`, before pull request 5546 merged, the results were the same; that output is `output-main-43487ef33.txt` there.

## Why it matters

The module's docstring promises that a surface reported as `UNAVAILABLE` could not be searched. Here git was searched, so a caller that reads exit code 3 or the "Could NOT search" line goes on to look for a search that has already been made, and cannot get exit code 1, the code for a complete search that found nothing. The line about where the symlink leads sends a reader to the wrong place.

No copy is missed and nothing is written. The failure has not been seen in agents' real work. On 2026-11-29 every `*.jsonl` changed in the last 30 days under ned-box's `~/.claude/projects` was searched for a line matching `is outside <path>, so git was not asked`; every hit was a constructed layout from a review or a reproduction, or program text.

## Where it was found

It was found in merge-lane-1's review 6102621973 of pull request 5546. That review's [inline comment](https://github.com/nedsnodes/nedsnodes/pull/5546#discussion_r4731147734) on a Timeshift sentence the pull request added says that the line on main already called the typed path "where the symlink leads now" and leaves that part out of the pull request.

## What to do

This corrects what the program already does. It adds no check, refusal or retry.

1. The case is a path whose spelling is inside the repository and whose real location is outside it: `_repo_relative_form` returns an absolute path for it, and a relative one when called with `spelling_as_written=True`. In this case, give git and the git reflog the spelling as written in the first pass, and run no second pass. One way is a new parameter of `build_report` that holds what git and the git reflog search, as `timeshift_wanted` does for Timeshift. Git's report then also gives its newest commit date to the Time Machine search, which the second pass's report never reaches. Every surface is still searched for what it is searched for today.
2. Print a line for this case that says what is searched: git and the git reflog search `out/x.md`, the spelling as written; the other surfaces search the path that `main()` gives them today. Call that path "where the symlink leads now" only when its directory equals `os.path.realpath` of that directory, so that the words depend on the path searched and not on the form that was typed; otherwise say it is searched as typed. Keep the rest of the existing line's rules: it names git and the git reflog only when they are not skipped, it adds the Timeshift sentence only when Timeshift is given a path other than the one named, and it says that a copy another surface saved before the symlink was made is not searched.
3. Add test cases to `scripts/find-deleted-path-across-backups-test.py` for `<repo>/out/x.md` and `./out/x.md`, each with `out` a symlink leading outside the repository:
   - With `--skip` given for every surface but git and the git reflog, and with git history that holds `out/x.md` and history that does not: git and the git reflog are each reported once, no "Could NOT search" line is printed, and the exit code is 0 when git holds the file and 1 when it does not.
   - The printed line names `out/x.md` for git and the git reflog. For `<repo>/out/x.md` it does not contain "where the symlink leads now"; for `./out/x.md` those words follow `<tmp>/elsewhere/x.md`. The sentence about a copy saved before the symlink is there. With `--skip git`, with `--skip reflog` and with both, the line names only the surface that is searched, and a `~/` path, a `../` path and `nedlern@ned-box:~/…` give a true line.
   - With the other surfaces' search functions replaced by recorders, as the test file's `main_through_symlink_with_other_surfaces_recorded` does, each is given the same path as on main. The Time Machine recorder, extended to keep its `newest_date_held` argument, is given the date of the commit that holds `out/x.md`.

A path outside the repository whose spelling is outside it too keeps today's report: git is `UNAVAILABLE`, because it holds nothing under any spelling of it. Whether a snapshot surface also searches the spelling as written is the subject of GHI [Find a copy that a snapshot saved before a symlink was made, in `scripts/find-deleted-path-across-backups.py`](https://github.com/nedsnodes/nedsnodes/issues/5512), not of this one.

The part of the reproduction script's output headed `== 1` is for GHI [`scripts/find-deleted-path-across-backups.py` accepts a path the system refuses](https://github.com/nedsnodes/nedsnodes/issues/5483), a separate root cause.
