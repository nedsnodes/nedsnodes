---
issue: "[The Timeshift search decodes listed paths lossily, so another agent-seat's file can rank above the exact `--repo` path](https://github.com/nedsnodes/nedsnodes/issues/5827)"
---

# The Timeshift search decodes listed paths lossily, so another agent-seat's file can rank above the exact `--repo` path

## Reproduction

`scripts/find-deleted-path-across-backups.py`, called the finder below, searches the backups for a lost file. Given a path relative to the repository its `--repo` option names, its Timeshift search looks the path's name up in the newest snapshot's file-name list (a gzipped list, kept on ned-box under `~/.cache/nedsnodes-timeshift-newest-snapshot-file-name-list/`, of every path in that snapshot). It ranks first the snapshot path that is exactly the file's full path inside `--repo`, the exact `--repo` path, called `exact_path` in the code. The lookup runs as a short Python program, the probe, on ned-box; the probe prints one HIT record per match, holding the match's path as listed and that path with its symlinks resolved inside the snapshot.

Run on ned-box on 2026-11-29, in a worktree at main commit `443299364f87b632786f163888ef06360e4cc1ed`, against a fake snapshot tree in a scratch directory. The real snapshots under `/mnt/backup/timeshift/snapshots` were not touched. The injected case is a snapshot holding two files whose names end in `notes.md`:

- the exact `--repo` file, `localhost/home/nedlern/agents/seat<U+FFFD>/notes.md`, under a directory whose name ends in the literal character U+FFFD;
- another agent-seat's file, `localhost/home/nedlern/agents/seat<0xff>/notes.md`, under a directory whose name ends in the byte 0xff, which is not valid UTF-8. It is a symlink to `/zz-other/notes.md`, so it resolves to `localhost/zz-other/notes.md`, a valid UTF-8 name.

The snapshot's file-name list names both. The reproduction script, `reproduce-with-search-timeshift.py`, builds that snapshot and calls `search_timeshift("notes.md", ..., on_ned_box=True, exact_path="/home/nedlern/agents/seat�/notes.md")`, which runs the real probe through the real `run_command`.

Command:

```
python3 /home/nedlern/nedsnodes-logs/seats/merge-lane-1/timeshift-search-lossy-listed-path-decoding-ranks-other-seat-over-exact-path-2026-11-29/reproduce-with-search-timeshift.py scripts/find-deleted-path-across-backups.py <an empty scratch directory>
```

Output, with the scratch directory shortened to `<fx>`:

```
status: FOUND
2 snapshot path(s) on ned-box have it, newest first:
    <fx>/snapshots/2026-11-29_10-00-01/localhost/zz-other/notes.md
    <fx>/snapshots/2026-11-29_10-00-01/localhost/home/nedlern/agents/seat�/notes.md
searched only snapshot 2026-11-29_10-00-01 on ned-box, from its file-name list; a full path, starting with /, searches every snapshot
recovered: ['<fx>/snapshots/2026-11-29_10-00-01/localhost/zz-other/notes.md']
exact --repo path in the snapshot: <fx>/snapshots/2026-11-29_10-00-01/localhost/home/nedlern/agents/seat�/notes.md
```

The exact `--repo` file is in the snapshot, yet the search ranks the other agent-seat's file first and recovers only that one. The full output is in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/timeshift-search-lossy-listed-path-decoding-ranks-other-seat-over-exact-path-2026-11-29/reproduce-output-at-main-443299364.txt`.

## What is wrong

Line numbers are on main at `443299364`, in `scripts/find-deleted-path-across-backups.py`.

- The probe that runs on ned-box writes each HIT record's resolved path and its path as listed as raw bytes (`emit`, line 2305). Before it writes a HIT, it refuses a resolved path that is not UTF-8 (lines 2318 to 2323), but it does not check the listed path.
- The finder reads the probe's output through `run_command`, which decodes it with `decode("utf-8", "replace")` (line 737). Byte 0xff therefore becomes U+FFFD, and the other agent-seat's listed path becomes the same text as the exact `--repo` path.
- `search_timeshift` marks a hit as exact when its listed path equals the `--repo` path (`exact_hits`, line 2157). Both hits pass, so both rank as exact, and the tie is broken by reverse order of the resolved path (lines 2159 and 2160). `localhost/zz-other/...` sorts after `localhost/home/...`, so it comes first, and line 2177 recovers it alone.


## How likely a real case is

Not likely today. The case needs a name that is not valid UTF-8 and a name holding a literal U+FFFD at the same place in two paths. On 2026-11-29 the newest snapshot's two file-name lists on ned-box, `~/.cache/nedsnodes-timeshift-newest-snapshot-file-name-list/2026-11-29_13-00-02.paths.gz` (one name per line) and `2026-11-29_13-00-02.nul-terminated-paths.gz` (NUL-terminated), each hold 467,506 names. Neither holds a name that is not valid UTF-8, nor a name holding U+FFFD. These were the only file-name lists in that directory. The counting script, `count-non-utf8-names-in-file-name-list.py`, and its outputs, `count-output-2026-11-29_13-00-02.txt` and `count-output-2026-11-29_13-00-02-nul-terminated.txt`, are in the same log-store directory as the reproduction. The Mac's Time Machine was not searched.

## Why it matters

When the case does occur, the finder reports FOUND and recovers another agent-seat's file as the version of the `--repo` file. The agent restores it and believes the right file was recovered. The exact match, which is in the snapshot, is not recovered.

## Where it was found

Codex finding fed8b2a4dd99 in merge-lane-1's review 6104964491 of PR [Timeshift search: a bare name reads the newest file-name list there is, NUL-terminated, and keeps what it found when the list cannot be read](https://github.com/nedsnodes/nedsnodes/pull/5755). The defect was already on main, and that pull request does not trigger it; Codex reproduced it on main and on that pull request's nn-head-commit by feeding two HIT records to the finder. Codex's report is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5755-45c2007e/codex-code-review-report.md`. The ranking by listed path came from commit `c8a7c0f87`, merged as PR [Timeshift search: a bare name reads the newest snapshot's file-name list, and every path is resolved and read inside its own snapshot](https://github.com/nedsnodes/nedsnodes/pull/5590).

## What to do

Have `search_timeshift` read the probe's output as bytes and decode each field with `os.fsdecode`, which keeps byte 0xff distinct from U+FFFD, instead of reading it through `run_command`, which replaces every byte that is not UTF-8 with U+FFFD. `fetch_bytes` (line 597) already runs a command and returns its output as bytes. Decoding losslessly fixes every comparison `search_timeshift` makes on a listed path at once: the `exact_hits` ranking at line 2157 and the choice of the newest copy under each full path at lines 2174 and 2175. The other fix Codex offered, having the probe compare the listed path with `exact_path` on the bytes and send the result in the HIT record, would leave that choice of the newest copy under each full path comparing lossily decoded text. The probe's check that a resolved path is UTF-8 (lines 2318 to 2323) then decides only whether a copy can be recovered, not which hit is the exact match.

Add a test to `scripts/find-deleted-path-across-backups-test.py` that builds the snapshot in the reproduction above in a scratch directory and runs `search_timeshift` with `on_ned_box=True`, so the real probe runs locally against it, as the reproduction script does. The test checks that the U+FFFD file ranks first and is the one recovered. A test through the file's `FakeRunner` would hand `search_timeshift` text already decoded, and so could not show the bytes being kept.
