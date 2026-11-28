---
issue: "[Find a copy that a snapshot saved before a symlink was made, in `scripts/find-deleted-path-across-backups.py`](https://github.com/nedsnodes/nedsnodes/issues/5512)"
---

# Find a copy that a snapshot saved before a symlink was made, in `scripts/find-deleted-path-across-backups.py`

## What is wrong

`scripts/find-deleted-path-across-backups.py` searches several surfaces for a deleted file: git, the git reflog, the agent transcripts, ned-box, the Mac's local snapshots, Time Machine and Timeshift. When the path given runs through a symlink, such as `./a/b.md` where `a` became a symlink to `real-a` after `a/b.md` was saved, the copy saved before the symlink sits under `a/b.md`.

Git and the git reflog search that spelling as well, when it is inside `--repo`; pull request [find-deleted-path-across-backups: refuse a path the system cannot reach, and name the spelling a symlink hides](https://github.com/nedsnodes/nedsnodes/pull/5344) adds that. The snapshot surfaces, local snapshots, Time Machine and Timeshift, do not. Every snapshot taken after the symlink holds `a` as the symlink itself, so testing `<snapshot>/…/a/b.md` with `test -e` follows the snapshot's own `a -> real-a` and answers with the newer file, offered as the older one. To avoid that false match, that pull request leaves the snapshot surfaces searching only `real-a/b.md`, where the symlink leads now. So a copy saved before the symlink, in an older snapshot, is reported NOT FOUND even though the snapshot holds it.

## Why it matters

The program is what an agent runs before it tells the user a file is gone. A NOT FOUND on a copy a snapshot holds is a false report that work is lost.

## What to do

For each snapshot, look at the snapshot's own copy of the directory that became a symlink, `a` here, without following it: a snapshot whose `a` is a real directory holding `b.md` holds the pre-symlink copy, and one whose `a` is a symlink does not. Report the first kind as FOUND under `a/b.md`; the second kind is still searched, and reported, under `real-a/b.md`. GHI [The Timeshift search follows an absolute symlink in a snapshot out to the live file, for a full path given outside --repo](https://github.com/nedsnodes/nedsnodes/issues/5477) plans resolving a path inside each snapshot, reading the snapshot's own symlinks, for Timeshift. Use one such function for all three snapshot surfaces: reuse 5477's if it has landed, and otherwise write it so that 5477 can use it. Keep it apart from the live-machine resolution that GHI [The file locator collapses `..` before following symlinks, so it and its backup search look for a cited path in the wrong directory](https://github.com/nedsnodes/nedsnodes/issues/5296) shares between the locator and the backup finder.

Test it with a snapshot layout where `a/b.md` is a real file in an older snapshot and `a` is a symlink to `real-a` in a newer one: the run must report the older snapshot's copy as FOUND under `a/b.md`, and must not offer the newer snapshot's `real-a/b.md` as that copy. A second test gives the live machine's `a` a different target and checks that the snapshot surfaces' results do not change, because a snapshot must be read from its own symlinks, not the live machine's. A third checks that each of the three snapshot surfaces calls the one shared function.
