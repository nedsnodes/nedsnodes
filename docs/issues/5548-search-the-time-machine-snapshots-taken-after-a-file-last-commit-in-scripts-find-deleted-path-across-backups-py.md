---
issue: "[Search the Time Machine snapshots taken after a file's last commit, in `scripts/find-deleted-path-across-backups.py`](https://github.com/nedsnodes/nedsnodes/issues/5548)"
---

# Search the Time Machine snapshots taken after a file's last commit, in `scripts/find-deleted-path-across-backups.py`

## What is wrong

`scripts/find-deleted-path-across-backups.py` searches several surfaces, the program's word for the places a copy can be kept, for a deleted file; Time Machine is one of them. When the git surface finds the file, it passes the last date git held it to `search_time_machine()`, which picks the snapshots to search with `_time_machine_candidates()` (lines 2292-2299 on main at b7548cba4):

```python
if newest_date_held:
    compact = newest_date_held.replace("-", "")
    before = [s for s in snapshots if _snapshot_datestamp(s) <= compact]
    if before:
        return before[:limit], True
return snapshots[:limit], False
```

When at least one snapshot is dated on or before that date, every snapshot dated after it is dropped, however few the earlier ones are and however high `snapshot_limit` is. A file can stay on disk, and be edited there, after its last commit, so the only copy, or the newest one, can be in a snapshot taken after that commit. The Time Machine surface then reports NOT FOUND, which the program's help defines as "this surface was genuinely searched and does not have it", while a snapshot it never opened holds the file.

## Why it matters

The program is what an agent runs before it tells the user a file is gone. A NOT FOUND on a copy that a Time Machine snapshot holds is a false report that work is lost.

## Evidence

Codex reproduced it during the review of pull request [Codex batch one: 25 reproduced fixes for GHIs 1043, 2476, 3433 and 5069](https://github.com/nedsnodes/nedsnodes/pull/5393), whose changes do not cause it: [review comment](https://github.com/nedsnodes/nedsnodes/pull/5393#discussion_r4729196823) in [review 6100498060](https://github.com/nedsnodes/nedsnodes/pull/5393#pullrequestreview-6100498060). With a fake runner listing two snapshots, the only copy in the newer one, a `newest_date_held` between their dates and `snapshot_limit=99`, `search_time_machine()` returned NOT FOUND on both that pull request's base and its head. The fault was injected through the runner; real runs were not searched for it.

## What to do

The required result: the Time Machine surface never reports NOT FOUND while a snapshot that could hold the file, one dated after the last commit included, was left unsearched; it reports the search as incomplete and says how to search the rest.

GHI [Bring every program, test, help text and unbuilt design into line with the wiki page on how a program reports success, failure and findings with its exit code](https://github.com/nedsnodes/nedsnodes/issues/2476) covers the neighbouring case in its survey group G9, a NOT FOUND after the snapshot limit cut candidates away. Item 15 of pull request 5393, open on 2026-11-28, fixes G9: it makes `_time_machine_candidates()` return every eligible snapshot, cuts them at the limit in `search_time_machine()`, reports eligible snapshots beyond the limit as incomplete, and adds `--time-machine-snapshot-limit`. It still leaves the snapshots dated after the last commit out of the eligible list, so this defect remains after it. Once G9's fix is on main, add those snapshots to the eligible list, after the ones on or before the date and oldest first, so the snapshots nearest the last commit come first; G9's incomplete report then covers them when the limit cuts them. With the default limit of 4 and four or more earlier snapshots, the run then reports the search as incomplete instead of NOT FOUND. The search loop already probes every candidate and lists every hit rather than stopping at the first, so a newer copy is reported beside an older one. When no snapshot is dated on or before the date, keep today's order, newest first, with `dated_by_git` False.

Enforce the required result where `search_time_machine()` returns NOT FOUND, not only through the candidate list: return NOT FOUND only when every snapshot that could hold the file is among those searched, and the incomplete report otherwise, so that a later change to `_time_machine_candidates()` cannot bring the false NOT FOUND back. Keep `dated_by_git` meaning what `_candidate_line()` and `_alternative_line()` read from it: that the first candidate predates the deletion as git can prove.

Test it with:
- the reproduction above, which must report FOUND from the newer snapshot;
- five snapshots before the date and one after holding the only copy, at the default limit, which must report the search as incomplete and print how to rerun with a higher `--time-machine-snapshot-limit`;
- `_time_machine_candidates()` alone, checking that whenever `dated_by_git` is True the first candidate is dated on or before `newest_date_held`, with snapshots after the date in the list.

GHI [Find a copy that a snapshot saved before a symlink was made, in `scripts/find-deleted-path-across-backups.py`](https://github.com/nedsnodes/nedsnodes/issues/5512) changes the same surface for a different cause, a path through a symlink; a fix of either should not undo the other's.
