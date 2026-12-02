---
issue: "[An index of which Markdown files cite which files, functions and sections, in the repository and the log-store](https://github.com/nedsnodes/nedsnodes/issues/6345)"
---

# An index of which Markdown files cite which files, functions and sections, in the repository and the log-store

**Priority: low.** The user approved this as a GHI for later on 2026-12-01; his words are quoted under Why. Build it only when a program needs to ask which files cite a given file, function or section.

## Why

In this issue a citation is a link to a file followed by a locator, such as a function's name, a heading's anchor or a quote that occurs once in the file, as GHI [A citation program: a writer that prints a citation for a line of a file, and a reader that checks a citation is found exactly once](https://github.com/nedsnodes/nedsnodes/issues/6343) describes. That citation program reads one cited file at a time, so the program cannot answer the opposite question, "which files cite this function?", which an agent asks when it renames or removes something. An index of citations would answer that question with one lookup.

The user asked for such an index on 2026-12-01, answering item 55 of the approval-walk cold-read-improvement-open-items-approval-walk-2026-11-26: "There needs to be a citation database or log, I think." When he approved item 55, at 2026-12-01 20:45 UTC, he put the index off: "we can do who cites it as a GHI for who knows when. Not important."

## Why it waits

These measurements were taken on ned-box on 2026-12-01 for the approval-walk's items 55 and 57, item 57 being the item that reported what an index would cost. Each search looked for the files that cite `explain-reply-cold-read-fast-read.py`. They were not measured again here.

- A search of the repository's 533 Markdown files took 0.009 seconds. The repository on its own needs no index.
- The same search of the log-store's 264,097 Markdown files took 9.8 seconds and found 892 files. Walk files, cold-read records and session-handoffs sit in the log-store, outside git.
- Later that day, just listing the log-store's Markdown files, 264,928 of them by then, took 39 seconds, and the list grows each day. An index that finds its changed files by listing them would pay at least that on each run.

No program asks the question today. An agent asks it by hand now and then, and a 10-second search answers it. A program that asked it for each of 1,000 files would spend about 2.7 hours on plain searches, at 9.8 seconds each; that program is the case for the index, and the index is built when such a program is.

## How to build it, when it is built

Build it the way the standing user-rulings store of GHI [ruling-agent keeps user-rulings, checks approval-walk items against them](https://github.com/nedsnodes/nedsnodes/issues/2118) is built, in PR [Standing user-rulings store: the index program, its store, index file and anchor list, and the first load (GHI 2118 build step 1)](https://github.com/nedsnodes/nedsnodes/pull/2194). A program rebuilds the store from the source files on a schedule, and no agent ever writes to it by hand. A missed run therefore only delays an update until the next run, and nothing written by hand can be forgotten. The index covers the Markdown in git and in the log-store, the repository included, so that one lookup answers for both. It records, for each citation, the file the citation sits in, the cited file and the locator.

The rulings store's reading code helps less than it seems. It remembers how far it has read each file and reads only the lines added since, which works because its files, transcripts and walk-minutes, only grow. A GHI-MD or a design is edited in the middle, so the index must read a changed file again whole.

These questions are for the index's design, not settled here: how it finds changed files without listing the whole log-store; how often it runs; where the store lives; how it records a citation whose cited file was renamed or deleted, or whose locator is found nowhere or twice; whether it covers only Markdown; and what it leaves out of a log-store that grows each day.

These issues bear on it:

- GHI [A program that rewrites each Markdown citation of a renamed file to the file's new path, taking the new path from git's rename history](https://github.com/nedsnodes/nedsnodes/issues/3054) plans a shared module that finds citations in Markdown; the index should use it if it exists by then.
- GHI [Before a seat is retired, report what still cites the paths the retirement removes](https://github.com/nedsnodes/nedsnodes/issues/226) plans a program that, once built, would ask which files cite a path; it is the nearest such program.
- GHI [Reference-integrity checker: links resolve and cited revision-paths exist — pure-code review check (and the home for what-else-can-code-check)](https://github.com/nedsnodes/nedsnodes/issues/42) holds the existing citation checks.

## Sources

The approval-walk's items are in its walk file, `cold-read-improvement-open-items-approval-walk-2026-11-26.md`, and the user's words are in its walk-minutes, `cold-read-improvement-open-items-approval-walk-2026-11-26-minutes.md`. On 2026-12-01 the approval-walk was still open, and the current copies of both files were in the agent-seat cold-read-improvement's checkout on ned-box, `nedlern@ned-box:/home/nedlern/agents/cold-read-improvement/docs/walk/`. When the approval-walk closes, `nn-systems/skills/walk-me-through/walk-files-ship.py` copies both into the log-store, at `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/`.

## Next action

None until a program needs to ask which files cite a given file, function or section. Whoever builds that program then writes a design for the index, as above, and puts it to the user.
