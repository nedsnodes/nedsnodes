---
issue: "[A citation program: a writer that prints a citation for a line of a file, and a reader that checks a citation is found exactly once](https://github.com/nedsnodes/nedsnodes/issues/6343)"
---

# A citation program: a writer that prints a citation for a line of a file, and a reader that checks a citation is found exactly once

**Priority: important.** The user marked this issue important when he approved it on 2026-12-01. The program has two commands, the writer and the reader, and they are one piece of work: the reader reads what the writer prints, so neither is built or merged without the other.

## Why

In this issue a citation is a link to a file followed by a locator: a name, an anchor or a quote that a search finds in that file and that marks the place cited. The Markdown file standard's rule "One canonical location for each fact" now asks that a citation into a file of more than about 200 lines carry a locator:

- in a Markdown file, the anchor of a heading, at the end of the link;
- in code, the name of the function, class, constant or option that holds the fact;
- where neither fits, a short quote of the fact's exact words that occurs once in the file;
- never a line number, because the next edit above the line moves it.

The rewritten rule is in the standard's section [Common part](https://github.com/nedsnodes/nedsnodes/blob/markdown-file-standard-common-part-and-one-section-per-kind-topic-branch/docs/nedsnodes-wiki/queue/nedsnodes-markdown-file-standard-common-part-and-one-section-per-kind.md#common-part), on the branch of the draft pull request [Markdown file standard: a common part and one section per kind, with the program that prints them for a path](https://github.com/nedsnodes/nedsnodes/pull/4895), which is not yet on main.

A line number moves under an edit. For example, merge-lane-2's follow-up request on PR [/explain stops a timed-out fast read with SIGTERM, then SIGKILL after 10 s](https://github.com/nedsnodes/nedsnodes/pull/6038) cited `cold-read-fast-read.py:1565`, and the fix for that request moved the code it pointed to. A locator an agent picks by hand fails in a different way: a quote may occur twice in the file, or not at all. This program lets code, rather than an agent following English, pick the locator, and lets code check that a citation still points to exactly one place.

## What the user approved

Both rulings were made in the approval-walk cold-read-improvement-open-items-approval-walk-2026-11-26; its files are named under Sources.

- Item 55, approved at 2026-12-01 20:45 UTC, approves this program. The item was written to wait on item 54, and the user answered it first.
- Item 54, approved afterwards, at 2026-12-02 05:02 UTC, approves the rule above.
- In approving item 55 the user wrote: "I would mark this a important GitHub issue. I think the reader and writer are atomic, so I would say the reader depends on the writer [...] Mostly this is used to, I think, just to prove citations are accurate or inaccurate." On what the reader reports, he wrote that "it's probably just more important for most things that it's either there or not there. And where it is sort of like a optional field, additional context kind of thing".
- Item 55's approved text sets the exact-match rule and the hint below: "You said citations need exact matching while rulings need a search for similar rulings, and that holds: the close line is only a hint after an exact match fails."
- The words it refers to are the user's reply to item 57 of the same approval-walk, on 2026-12-01, which the walk-minutes record as moved on, no decision: "I think rulings want to find similar rulings to make sure they don't conflict. Citations probably don't want that feature. [...] Though I could see a use for similar citations if the citation is misquoted. So you could say, I can't find citation A, but this is close."

## What to build

One Python program with two commands, the writer and the reader. It takes arguments and prints plain text, so that agents, other programs and hooks can call it. Today agents call it by hand; no program calls it yet.

**The writer.** Given a file and a line number, it prints the citation to paste: a link to the file followed by the locator for that line.

- In code, the locator is the name of the function, class or constant that encloses the line. For example, line 139 of `nn-systems/skills/explain/explain-reply-cold-read-fast-read.py` lies inside the function `run_fast_read`, which starts at line 121, so the writer prints the link to that file followed by `run_fast_read`.
- In Markdown, the locator is the anchor of the heading above the line, at the end of the link.
- Where the line is in no function and under no heading, the locator is a quote of the line's own words. When the quote occurs more than once in the file, the writer lengthens it with the words around it until it occurs once.
- In a transcript, the citation keeps the line number. A transcript only grows, so a line number in it never moves. The standing user-rulings store of GHI [ruling-agent keeps user-rulings, checks approval-walk items against them](https://github.com/nedsnodes/nedsnodes/issues/2118) already links each of the user's messages to its transcript line this way.

**The reader.** Given a citation, it opens the one file the link names and searches only that file. Quoted copies of the same words in other files therefore never confuse it.

- Its main output is whether the citation is found exactly once: for a name, its definition, not its uses; for an anchor, the heading; for a quote, the line that holds it. Found exactly once, it exits 0.
- Where the citation points, such as the whole function or section and its place in the file, is an optional extra field of the output.
- When the citation is found nowhere, or in more than one place, the reader says which of the two it is, exits nonzero, and prints the line of that one file closest to the citation as a hint, so that a misquoted citation reads "not found, but this is close".
- When the citation cannot be read at all, such as a missing file or a citation in no form the reader knows, the reader says so and exits nonzero.

**Exact match only.** A citation counts as found only when its locator matches the file exactly. The closest line is a hint printed after the exact match has failed, chosen by comparing the citation with each line of that one file; it never makes a citation count as found. The program uses no retrieval-augmented generation (RAG) and searches no other file, so no separate GHI for similar citations is filed.

**Cost.** Each call reads one file, so its cost does not grow with the number of citations in the project. On ned-box on 2026-12-01, starting Python and parsing `nn-systems/cold-read/cold-read-fast-read.py`, 2,124 lines, took 0.035 seconds, most of it Python starting up. That was measured for the approval-walk's item 56 and not measured again here.

**Tests.** The pull request carries at least these tests:

- a round trip: the writer runs on sample lines of Python, Markdown and plain text, and the reader exits 0 on each citation it prints;
- the reader exits nonzero, and names the case, for a citation found nowhere, one found twice, a missing file and a citation in no known form;
- a code span that looks like a Markdown link is not read as a link, the defect of GHI [The Markdown citation checks read a code span that looks like a Markdown link as a link](https://github.com/nedsnodes/nedsnodes/issues/5946);
- if the reader reuses `scripts/locate-file-copies-across-machines.py`, a cited path with `..` through a symlink resolves to the right file, the defect of GHI [The file locator collapses `..` before following symlinks, so it and its backup search look for a cited path in the wrong directory](https://github.com/nedsnodes/nedsnodes/issues/5296).

## What not to build

- **No placeholder form.** A placeholder such as `{{cite explain-reply-cold-read-fast-read.py run_fast_read}}`, filled in by a program when a file is read, is not built. A person on GitHub and an agent opening the file would see the placeholder, not the words. A program that needs the cited words calls the reader when it runs, and a document a person reads keeps the citation and its quote. The user agreed in item 55: "I think I'm fine without the placeholder."
- **No check of the citations already in the project's Markdown.** The user ruled twice not to build one:
  - On 2026-09-17 he dropped the quoted-span check of `scripts/md-drift-lint.py`, because it had to guess which quoted words were quotations and which file each came from. The section "Ruled 2026-09-17: drop the check" of GHI [md-drift-lint's quoted-span check blames correct prose: eleven of thirteen standing quote findings are not drift](https://github.com/nedsnodes/nedsnodes/issues/464) records it.
  - On 2026-11-08 he chose to build nothing for GHI [Nothing reports Markdown that still cites a constant or function by a name a pull request renamed or removed](https://github.com/nedsnodes/nedsnodes/issues/2841) until a second case shows harm. Its GHI-MD's section [What the user ruled, 2026-11-08](https://github.com/nedsnodes/nedsnodes/blob/main/docs/issues/2841-nothing-reports-markdown-that-still-cites-a-constant-or-function-by-a-name-a-pull-request-renamed-or-removed.md#what-the-user-ruled-2026-11-08) records it.
- **No index of which files cite what.** That index is the separate, low-priority GHI [An index of which Markdown files cite which files, functions and sections, in the repository and the log-store](https://github.com/nedsnodes/nedsnodes/issues/6345), built only when a program needs it.

## Build details the builder settles

The builder settles each of these in this GHI-MD before writing code, and asks the user about any that changes what he sees or must do:

- The program's path and name, and the names of its two commands.
- The exact text of a citation, written and parsed by one shared module, so that the reader reads what the writer prints and what item 54's rule tells a person to write. GHI [Cite files by name, not by path](https://github.com/nedsnodes/nedsnodes/issues/610) records the user's ruling of 2026-09-28 that bare file names are best unless the text is a message shown to the user; item 54's form starts with a link to the file. The builder settles how the writer's link agrees with that ruling, and asks the user if the two conflict.
- How the writer tells a transcript from other files, by a fixed rule in code such as its path and extension, and how the reader checks a transcript citation, whose locator is a line number.
- How the writer and the reader treat a file of about 200 lines or fewer, which item 54's rule lets a citation link without a locator; whether the program counts the lines against an exact limit.
- How the reader finds a definition in each kind of file the project cites, Python and Markdown first, and what the writer and the reader do with any other kind of file.
- The writer's choice in the harder cases: nested functions and methods, a constant assigned over several lines, a line above the first heading, two headings with the same text, a heading inside a fenced code block, a blank or very short line, and a line in no function and under no heading whose whole text occurs more than once in the file.
- How the closest line is chosen, and the exit statuses and output form of the reader, its optional location field included.
- Whether the rule "One canonical location for each fact" should tell a writer to run the writer and paste what it prints; that changes the Markdown file standard, so it goes to the user.

## Related issues

These are related; none of them is a requirement of this issue, apart from the two tests named above.

- GHI [Reference-integrity checker: links resolve and cited revision-paths exist — pure-code review check (and the home for what-else-can-code-check)](https://github.com/nedsnodes/nedsnodes/issues/42): its `scripts/dangling-path-citation-check.py` and `scripts/stale-code-citation-check.py` already find citations of paths and code lines.
- GHI [A program that rewrites each Markdown citation of a renamed file to the file's new path, taking the new path from git's rename history](https://github.com/nedsnodes/nedsnodes/issues/3054) plans a shared module that finds citations in Markdown; the reader can use it, when it exists, rather than add another parser.

## Sources

The approval-walk's items 54 to 57 are in its walk file, `cold-read-improvement-open-items-approval-walk-2026-11-26.md`, and the user's words and rulings are in its walk-minutes, `cold-read-improvement-open-items-approval-walk-2026-11-26-minutes.md`. On 2026-12-01 the approval-walk was still open, and the current copies of both files were in the agent-seat cold-read-improvement's checkout on ned-box, `nedlern@ned-box:/home/nedlern/agents/cold-read-improvement/docs/walk/`. When the approval-walk closes, `nn-systems/skills/walk-me-through/walk-files-ship.py` copies both into the log-store, at `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/`.

## Next action

The builder settles the build details above in this GHI-MD, then builds the writer and the reader in one pull request with the tests above. The issue is done when that pull request merges.
