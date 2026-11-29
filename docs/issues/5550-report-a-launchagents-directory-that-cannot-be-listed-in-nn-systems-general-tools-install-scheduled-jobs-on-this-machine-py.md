---
issue: "[Report a LaunchAgents directory that cannot be listed, in `nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py`](https://github.com/nedsnodes/nedsnodes/issues/5550)"
---

# Report a LaunchAgents directory that cannot be listed, in `nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py`

## What is wrong

On the Mac, `plists_not_in_table()` in `nn-systems/general-tools/install-scheduled-jobs-on-this-machine.py` (lines 823-845 on main at b7548cba4) finds the plists this program wrote for jobs that are no longer in the table, the scheduled-jobs table `nn-systems/general-tools/scheduled-jobs-on-each-machine.json`. It returns no plists when `~/Library/LaunchAgents` is not a directory, and otherwise lists it with `launch_agents_directory.glob("*.plist")`. `Path.glob()` does not raise when it cannot read a directory: on a directory that exists but cannot be listed, it yields nothing. Python 3.14.4 on ned-box, run on a directory with mode 000 that holds one `.plist`, gives `is_dir()` True and `glob("*.plist")` `[]`; the Mac's Python was not tried (unverified there).

So when the directory cannot be listed, `plists_not_in_table()` answers that there are no retired plists. Its two callers take that answer as true: `--remove-not-in-table` (`remove_not_in_table_mode()`, line 969) removes nothing and, when no crontab line is retired either, prints that there is "no plist this installer wrote, outside the table"; `--check` (`check_mode()`, line 1049) reports no plist as NOT IN THE TABLE and, when nothing else differs, exits 0.

GHI [Bring every program, test, help text and unbuilt design into line with the wiki page on how a program reports success, failure and findings with its exit code](https://github.com/nedsnodes/nedsnodes/issues/2476) covers the neighbouring case in group G21 of its survey of exit-code defects: a plist in the directory that cannot be read. Item 12 of pull request [Codex batch one: 25 reproduced fixes for GHIs 1043, 2476, 3433 and 5069](https://github.com/nedsnodes/nedsnodes/pull/5393), open on 2026-11-28, fixes G21: `plists_not_in_table()` returns the read errors beside the plists it found, `--remove-not-in-table` prints each as `KEPT: could not read plist: <error>` on stderr, and `--check` reports them, with the exit codes the program's module docstring states. It still lists the directory with `glob()`, so this defect remains after it.

## Why it matters

`--check` is the program's report that the machine's scheduled jobs match the table. An exit 0 from a check that could not look is a false report of success, and a retired launchd job keeps running without anyone being told.

## Evidence

Codex reproduced it during the review of pull request 5393, whose changes do not cause it: [review comment](https://github.com/nedsnodes/nedsnodes/pull/5393#discussion_r4729196830) in [review 6100498060](https://github.com/nedsnodes/nedsnodes/pull/5393#pullrequestreview-6100498060). With `os.scandir` made to raise `PermissionError` for an existing directory, the listing returned no entries on both that pull request's base and its head. The fault was injected; real runs were not searched for it.

## What to do

Replace `sorted(launch_agents_directory.glob("*.plist"))` with a listing that raises, such as `sorted(p for p in launch_agents_directory.iterdir() if p.suffix == ".plist")`, and keep the `is_dir()` guard, so that a missing directory still means no plists. Catch an `OSError` from the listing and report it the way a plist that cannot be read is reported:
- If pull request 5393's item 12 is on main, add the listing error to the errors `plists_not_in_table()` returns; both modes then report it with the exit codes item 12 gives a read error.
- If it is not, do item 12's part for this one error: return it beside the plists found, have `--remove-not-in-table` print it as KEPT on stderr and exit 1, and have `--check` print it and exit nonzero, as G21 in GHI 2476 asks.

Either way, `--remove-not-in-table` must not print its "absent: ... no plist this installer wrote, outside the table" line when the listing failed, because it did not look.

Test it by making the listing raise `PermissionError`: `--check` and `--remove-not-in-table` must each name the directory and the error, and neither may exit 0 or print the "absent" line.
