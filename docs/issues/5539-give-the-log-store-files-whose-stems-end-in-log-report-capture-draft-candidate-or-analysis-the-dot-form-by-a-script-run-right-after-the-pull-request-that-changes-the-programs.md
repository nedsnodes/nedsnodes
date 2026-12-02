---
issue: "[Give the log-store's files whose stems end in -log, -report, -capture, -draft, -candidate or -analysis the dot form, by a script run right after the pull request that changes the programs naming them](https://github.com/nedsnodes/nedsnodes/issues/5539)"
kind: design
---

# Give the log-store's files whose stems end in -log, -report, -capture, -draft, -candidate or -analysis the dot form, by a script run right after the pull request that changes the programs naming them

## What is wrong

The naming page, `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md`, defines a filename suffix as the closing part of a filename stem that marks the file's kind, written today with a leading hyphen or a dot. Draft PR [Rename the 20 reusable-prompt files to .prompt.md and .instructions.md endings](https://github.com/nedsnodes/nedsnodes/pull/5523), which replaced the closed PR 5222, makes the dot the rule for a filename suffix, and keeps the hyphen in three cases: in a program's `-test` and `-hack`, which GHI [Rename every file whose name ends in -test, -common or -hack to end in .test, .common or .hack](https://github.com/nedsnodes/nedsnodes/issues/5292) asks to rename; in a hyphenated suffix the page still lists, until the pull request that renames its files and the programs that read them; and in a file kept in the log-store.

Many files in the log-store, `/home/nedlern/nedsnodes-logs/` on ned-box, have a stem that ends in one of six suffixes in the hyphen form: `-log`, `-report`, `-capture`, `-draft`, `-candidate` and `-analysis`, as in `analysis/2026-10-05-concurrent-test-runs-on-one-machine-codex-astra-report.md`. The dot form writes the same suffix after a dot instead, as in `analysis/2026-10-05-concurrent-test-runs-on-one-machine-codex-astra.report.md`. Git does not track the log-store, so a pull request cannot carry these renames; a script must make them on ned-box. The third case, the log-store's, is item 15 of approval-walk agent-instructions-editor-backlog-decisions-approval-walk-2026-11-26, which the user approved on 2026-11-28 and which PR 5523 carries as the words "a file kept in the log-store keeps its hyphen" in the page's definition of a suffix; this GHI removes that case.

Renaming the files is easy; keeping the programs in step with the rename is the work. If a program still writes `merge-batch-log.md` after the script has renamed the old file to `merge-batch.log.md`, a record that program adds to over time is split between two files.

## What the user approved

On 2026-11-28 at 21:01Z, approving item 15, the user wrote: "I guess a approve. If we should rename the log files, we can do that too. We just have to do that outside of Git. So yeah, so I approve your make the change when it's time to make the change, but I think if we need to change log files, we can do that anytime we feel like with a little script. And then we'll have to, if you want to make that script atomic with the whatever changes we need to make the log files follow the same period subtype stuff as everything else, that's another item to walk through, I guess." At 22:00Z he answered "A" to item 17 of the same approval-walk, which approves filing this GHI and these decisions:

- One pull request changes the naming page, every program that writes or reads files with these suffixes, and every citation of a renamed file, and carries the rename script.
- merge-lane-2 runs the script on ned-box right after the merge, before any agent-seat runs the changed programs.
- The script first checks every new path, and renames nothing when a file already exists at any of them. It then prints each file it renames, and exits nonzero on any failure.
- agent-instructions-editor owns the GHI, to build after PR 5222 merges.

Both items are under their headings, "## Item 15 of 96" and "## Item 17 of 94", in `nedlern@ned-box:/home/nedlern/agents/agent-instructions-editor/docs/walk/agent-instructions-editor-backlog-decisions-approval-walk-2026-11-26.md`, and his two answers are lines 136 and 145 of its walk-minutes, `nedlern@ned-box:/home/nedlern/agents/agent-instructions-editor/docs/walk/agent-instructions-editor-backlog-decisions-approval-walk-2026-11-26-minutes.md`. Everything under "What to build" beyond these decisions is this GHI-MD's author's proposal, which the user has not seen.

## How big it is

These counts size the work; neither is the list the work changes. On 2026-11-28, `find /home/nedlern/nedsnodes-logs -type f -regextype posix-extended -regex '.*-(log|report|capture|draft|candidate|analysis)\.[A-Za-z0-9]+'` found 10,635 files whose stem ends in one of the six suffixes. Another 28,325 files have one of the suffixes followed by more words, as in `seats/merge-lane/nedschorus-project-overview-draft-2026-09-08.md`, and the log-store holds 424 symbolic links. Item 17 gave 10,707 files and 44 programs, from searches it does not record. On main at commit 8ac2ccc9a, `git grep -lE` for the six suffixes followed by `.md`, `.jsonl`, `.json`, `.txt` or a closing quote, in `*.py`, `*.sh`, `*.js` and `*.ts` files, found 33 files other than nn-test-suites; that search misses programs without those extensions and names joined at run time, and matches flags such as `"--report"`.

## What to build

One pull request carries all of these:

- The naming page's change: the six suffixes take the dot form, in the log-store and in the filename forms the page gives, such as `<subject>-draft.md`, and the words "a file kept in the log-store keeps its hyphen" go.
- The project glossary's entries that write these suffixes in the hyphen form, such as **-draft**, changed to the dot form.
- Every program that writes, reads or matches a log-store file by one of these suffixes, changed to the dot form, with its nn-test-suite changed to match.
- Every citation of a renamed file in the repository's tracked files, rewritten to its new path, except where a GHI-MD such as this one names an old path on purpose.
- The rename script: a one-off data migration program with its nn-test-suite. It takes the log-store's directory as an argument, so its nn-test-suite runs it on a directory of its own. It builds the map of old path to new path for every regular file under that directory whose name, before its last extension, ends in one of the six suffixes, the files the `find` command above lists. With `--dry-run` it prints the map, one line per file, and renames nothing; the pull request's author rewrites the tracked citations from that map. Without `--dry-run`, it first checks every new path, and renames nothing when anything, a file, a directory or a symbolic link, broken or not, already exists at any of them, printing each such path. It then renames each file in a way that never replaces a file at the new path, even one that appeared after the check, and prints a line for each file it renames; it stops at the first rename that fails. Last, it searches the directory again, and exits nonzero when any regular file whose name, before its last extension, ends in one of the six suffixes is left, as it also does on any other failure. A rerun after a failure finds only the files still in the hyphen form, so it renames only those.

The pull request's description gives the command that runs the rename script. merge-lane-2 runs it on ned-box right after the merge, before any agent-seat runs the changed programs, and sends the agent-seat agent-instructions-editor its output whenever it exits nonzero.

## What to do next

The agent-seat agent-instructions-editor owns this GHI. Item 17 names PR 5222, which was closed unmerged and which PR 5523 replaced, so PR 5523 is the one to wait for: build this GHI after PR 5523 merges, or, if PR 5523 is closed unmerged, after the pull request its closing comment names merges. Until then, build nothing for this GHI: the log-store's files and the programs that name them keep the hyphen form. The GHI is done when merge-lane-2's run of the rename script exits zero.

## Deferred-decisions

- Whether files with a suffix followed by more words, such as `seats/merge-lane/nedschorus-project-overview-draft-2026-09-08.md` or a `<subject>-candidate-2.md`, are renamed too, and to what.
- How agent-sessions and scheduled jobs on either machine that are running when the rename script runs, or that still run code from before the merge, are kept from writing an old name.
- How hyphen-form files that reach the log-store after the rename, such as drafts moved in from `docs/drafts/` or cold-read-records shipped from a checkout, are renamed or refused.
- What merge-lane-2 and agent-instructions-editor do when the rename script finds a file already at a new path, or exits nonzero again after a rerun.
- What happens to citations of renamed files outside the repository's tracked files: in GitHub issues and pull requests, in the log-store's own files, and in copies such as a cold-read-record's frozen-copy under `target/`.
- Whether names with no extension or more than one, such as `x-log` or `x-log.tar.gz`, or a stem that is only the suffix, such as `-log.md`, are renamed, and how.
- Whether files in the log-store that the naming page says are not logs, because their extension is one of code, settings or a picture, such as `.py` or `.png`, or is one neither of its lists names, such as `.csv`, are renamed too.
- How symbolic links in the log-store that are, or point at, a renamed file are handled.
- Whether the repository's tracked files whose stems end in one of the six suffixes, such as `docs/drafts/merge-gate-test-plan-draft.md` and `docs/issues/142-draft-md-prompt-research-report.md`, are renamed in the same pull request.
- Whether the rename script and its nn-test-suite stay on main after merge-lane-2 runs it, and the script's path and name.
- The format of the `--dry-run` map's lines, chosen so that a path holding a line break or the separator cannot be misread.

## Outcome

Not planned: the user decided against renaming the log-store's existing files. On 2026-12-02 at 05:37Z he answered "A" to item 40 of approval-walk nedsnodes-moving-the-project-to-nodes-and-state-machines-2026-11-28-2, "Mark the other six filename suffixes with a double underscore too, such as `merge-gate-test-plan__draft.md`". Option A gives the six suffixes the double-underscore form, `__log`, `__report`, `__capture`, `__draft`, `__candidate` and `__analysis`, in place of the dot form this GHI planned. It also keeps the names of the log-store files already written, because other records cite them by path. He did not choose option B, which would also have renamed those files. The item is under the heading "## Item 40 of 51" in `nedlern@ned-box:/home/nedlern/agents/MD-skills/docs/walk/nedsnodes-moving-the-project-to-nodes-and-state-machines-2026-11-28-2.md`, and his answer is line 306 of the walk-minutes beside it, `nedlern@ned-box:/home/nedlern/agents/MD-skills/docs/walk/nedsnodes-moving-the-project-to-nodes-and-state-machines-2026-11-28-2-minutes.md`.

So no rename script is built, and the log-store's files keep their hyphen names. PR [Rename the -draft filename suffix to __draft](https://github.com/nedsnodes/nedsnodes/pull/6379) changed the naming page and the programs for `-draft`. [PR 6545](https://github.com/nedsnodes/nedsnodes/pull/6545) does the same for the other suffixes, and makes the programs that read older log-store files accept both the hyphen form and the double-underscore form.
