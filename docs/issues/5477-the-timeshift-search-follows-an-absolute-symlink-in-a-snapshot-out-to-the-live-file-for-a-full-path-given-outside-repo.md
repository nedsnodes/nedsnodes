---
issue: "[The Timeshift search follows an absolute symlink in a snapshot out to the live file, for a full path given outside `--repo`](https://github.com/nedsnodes/nedsnodes/issues/5477)"
---

# The Timeshift search follows an absolute symlink in a snapshot out to the live file, for a full path given outside `--repo`

## What is wrong

`scripts/find-deleted-path-across-backups.py` searches Timeshift for a full path by testing `$snap/localhost<path>` in each snapshot. For a full path outside the repository `--repo` names, it builds that test from the path as given, without resolving its symlinks against the snapshot. When a snapshot holds an absolute symlink on that path, such as a directory link to `/home/nedlern/...`, the shell follows the link out of the snapshot to the live file system. The finder then reports FOUND, and the copy it recovers holds the live file's bytes, labelled as the snapshot's. When the live file is gone, the same search reports NOT FOUND although the snapshot holds the file under the link's target.

On main at commit `c63d9bc2727d`:

- `_repo_relative_form` (line 1490) returns a full path outside `--repo` unchanged, at line 1502. Only a path inside `--repo` is resolved with `os.path.realpath`, and that is resolved on the live machine, not in the snapshot.
- `build_report` passes that path to `search_timeshift` at line 2478.
- `_timeshift_probe_script` writes `target="$snap/localhost"<path>` and `[ -e "$target" ]` at lines 2031 and 2032. `-e` follows every symlink on the path, and the recovery step reads the same path, so it follows them too.

The search by git blob id has the same shape: `search_timeshift_after` reads `"%s/%s/localhost%s" % (snapshot_root, snapshot, path)` at line 944. That route was judged from the code only and was not reproduced (unverified).

## Reproduction

Run on ned-box on 2026-11-28, in a detached worktree at main commit `c63d9bc2727d`, against a fake snapshot tree in a scratch directory `<fx>`. The real `/timeshift` and `/mnt/backup/timeshift/snapshots` were not touched.

1. Make the live directory `<fx>/live/agents/seat/` holding `notes.md` with the text `LIVE bytes, written after the snapshot`, and the live symlink `<fx>/live/Projects/nedsnodes` pointing to the absolute path `<fx>/live/agents/seat`.
2. Make the snapshot `<fx>/snapshots/2026-11-01_00-00-00/localhost`, holding the same absolute symlink at `localhost<fx>/live/Projects/nedsnodes`, and its own `localhost<fx>/live/agents/seat/notes.md` with the text `SNAPSHOT bytes, as of 2026-11-01`.
3. Run:

   ```
   python3 scripts/find-deleted-path-across-backups.py "<fx>/live/Projects/nedsnodes/notes.md" --repo <the worktree> --timeshift-snapshot-root "<fx>/snapshots" --found-copies-root "<fx>/found-cli" --skip localsnapshots --skip git --skip reflog --skip logstore --skip transcripts --skip timemachine
   ```

It printed `timeshift FOUND`, naming `<fx>/snapshots/2026-11-01_00-00-00/localhost<fx>/live/Projects/nedsnodes/notes.md`, and exited 0. The copy it wrote holds `LIVE bytes, written after the snapshot`; the snapshot's own copy, `SNAPSHOT bytes, as of 2026-11-01`, was never read.

With step 1's live `notes.md` left out, as when the file was deleted, `search_timeshift` on the same tree returned NOT FOUND, `searched every snapshot under <fx>/snapshots on ned-box`, although the snapshot holds the file.

The script that builds the tree and calls `search_timeshift` directly is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/timeshift-probe-follows-snapshot-absolute-symlink-2026-11-28/reproduce-with-search-timeshift.py`. Run it as `python3 <script> <a worktree at main> <an empty scratch directory>`.

## Why it matters

The finder exists to recover an older version of a file, and its report and its found-copies folder say the copy came from the snapshot. A user or agent who restores that copy puts back today's bytes and believes the older version was recovered. The NOT FOUND case tells an agent that no snapshot holds a file that one does hold. A full path that crosses an absolute symlink is an ordinary query on ned-box, where checkout paths under `/home/nedlern` can be links (unverified).

## Where it was found

merge-lane-1's round 2 review of pull request [Timeshift: a bare-name search reads the newest snapshot's file-name list, written each hour](https://github.com/nedsnodes/nedsnodes/pull/4981), review 6099270942, Codex finding a8bbaedf033c, inline comment <https://github.com/nedsnodes/nedsnodes/pull/4981#discussion_r4728077472>. That review reproduced the defect for a full path inside `--repo` at that pull request's head `1a163f29`, a route the pull request adds by passing the path as typed. The route outside `--repo`, which this issue is for, is already on main, and the reproduction above was run on main.

## What to do

Resolve the full path against the snapshot root before the probe tests it and before the recovery step reads it, so that no step leaves the snapshot. Do the resolution in the probe script that runs on ned-box, because the finder may run on the Mac and reach the snapshots over ssh. Resolve the path as given, component by component, inside the snapshot, as a `chroot` into that snapshot's `localhost` would:

- read an absolute link target as a path under that snapshot's `localhost`;
- read a relative link target from the link's own directory in the snapshot;
- let a `..` that would climb above `localhost` stay at `localhost`;
- report a link whose target the snapshot does not hold as that snapshot not holding the path, and a symlink loop as that snapshot not being searched.

This is the fix Codex suggested in the finding above, and the way the route inside `--repo` will do it once pull request 4981's next round lands. Share one resolution among every route that reads a snapshot: a full path inside `--repo`, a full path outside it, and the search by git blob id at line 944.

Write the test as one table, in the way `scripts/find-deleted-path-across-backups-test.py` builds its fakes: a fake snapshot holding an absolute symlink, run through each of those three routes, once with the live file present and once with it deleted. With the live file present, the recovered copy must hold the snapshot's bytes; with it deleted, the search must report FOUND. A route that misses the shared resolution then fails its row, and the blob-id row settles whether that route has the defect.

Three open pull requests change this file: [Timeshift: a bare-name search reads the newest snapshot's file-name list, written each hour](https://github.com/nedsnodes/nedsnodes/pull/4981), [find-deleted-path-across-backups: refuse a path the system cannot reach, and name the spelling a symlink hides](https://github.com/nedsnodes/nedsnodes/pull/5344), and [Locator resolves ".." after following symlinks, sharing one function with the backup finder](https://github.com/nedsnodes/nedsnodes/pull/5377). Build the fix on whichever of them has merged by then. The last of them belongs to [The file locator collapses `..` before following symlinks, so it and its backup search look for a cited path in the wrong directory](https://github.com/nedsnodes/nedsnodes/issues/5296), which decides that the locator and the backup search share one path-resolution function. That function resolves on the live machine. The snapshot resolution is a separate function beside it, which starts from the path as given and never from the path the live machine resolved, because the live machine's links may differ from the snapshot's.
