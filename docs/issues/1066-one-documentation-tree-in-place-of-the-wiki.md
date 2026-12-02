---
issue: "[One documentation tree in place of the wiki and the rest of docs, with Obsidian opened on it](https://github.com/nedsnodes/nedsnodes/issues/1066)"
---

# One documentation tree in place of the wiki and the rest of docs, with Obsidian opened on it

The repository keeps its documentation in two areas: the wiki, `docs/nedsnodes-wiki/`, and the rest of `docs/`. The user does not want two documentation areas. This GHI records two proposals of his, neither yet decided: to make the two areas one tree, and to have Obsidian on the Mac open a copy of the project's Markdown files, from which a program hands his edits to the wiki-agent to carry into the files on main. It waits until the user takes it up; whether his words of 2026-11-30 do that is the first open question below.

## Why

Agents read single files by path, never the whole wiki, so setting the wiki apart from the rest of `docs/` does not change what an agent reads. Almost everything in `docs/` is markdown already, and the user reads and edits markdown in Obsidian. The user, 2026-10-05: "I don't really want two docs areas, wiki and non wiki. And agetns don't have to read the whole wiki, just what they need. So maybe a separate docs and wiki is stupid".

## What is there today

Measured on main on 2026-10-05 with `git ls-tree -r --name-only origin/main docs/`:

- `docs/` holds 146 files, 144 of them markdown: `docs/issues/` 107, `docs/agents/` 18, `docs/nedsnodes-wiki/` 12, and the rest in `docs/cross-project/`, `docs/design-to-main/`, `docs/drafts/`, and in a founding-era directory since removed.
- 75 files on main name `docs/nedsnodes-wiki` (`git grep -l nedsnodes-wiki origin/main`), 32 of them in `CLAUDE.md`, `.claude/`, `scripts/` and `nn-systems/`.
- The instruction-file guard lists the wiki among the directories the user reviews: `REVIEWED_HOME_DIRECTORY_PREFIXES` in `.claude/guard-hooks/instruction-file-guard.py`.
- The Obsidian vault is on the Mac, over `docs/nedsnodes-wiki/` in the Mac's own clone, `/Users/el/Projects/nedsnodes`, as GHI [Host the project's Obsidian wiki vault — waits for the user's word](https://github.com/nedsnodes/nedsnodes/issues/482) records. The ned-box clone has no `.obsidian` directory.
- ned-box became the project's server after the vault was set up, and the Mac mounts ned-box's home directory over SMB as `/Volumes/nedhome/`, so Obsidian on the Mac can open a directory of the ned-box clone directly.

## The proposal

### One documentation tree (2026-10-05)

One documentation tree in place of the wiki and the rest of `docs/`. A change would touch every path that names `docs/nedsnodes-wiki/`, the file-naming and location standards page `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md`, the guard's list of reviewed directories, and the glossary `docs/nedsnodes-wiki/nedsnodes-glossary.md`, if "wiki" stops being a project word.

### Obsidian opens a copy, and the wiki-agent carries the user's edits back (2026-11-30)

The user, 2026-11-30, answering item 34 of approval-walk ned-box-helper-open-items-approval-walk-2026-11-26: "but just because we need a project wide overview doesn't mean we have a useful one. What do agents need to know about the project that reading the project quickly won't give them. I think what this actually needs is for us to put the wiki together and get it running in obsidian. That whole wiki is the project overview, but we'll also need a wiki home page with a short overview that helps guide a reader to the right stuff in the wiki or in the rest of main. I'm think that the obsidian wiki should let a obsidian user read almost every MD file we use. I was thinking the wiki would be a copy of all the relevant MD files on main, and we'd write a script that would see if the local wiki was edited by the user, and if so, tell the wiki agent to bring those changes back into the master MD files, carefully, to follow the usual rules and to bring in the user to help if necessary (in a merge conflict kind of way). So the user could use obsidian to see most MD pages, and perhaps prose snippets, and edit a copy of them, then the appropriate agent would work to update the masters based on the user edits, but not blindly, carefully and with the user's help if there were unfixable conflicts. I know we talked about having a wiki-guide or wiki-master, but I don't think we actually have one. Maybe it's a task, ghi, walk item or PR lurking somewhere. Your thoughts?"

The walk-minutes, `nedlern@ned-box:/home/nedlern/agents/ned-box-helper/docs/walk/ned-box-helper-open-items-approval-walk-2026-11-26-minutes.md`, record those words at line 266, with his answer at 07:20Z. On the same day, at 16:25Z (line 277), he approved item 35, "Record your Obsidian copy-and-sync proposal in GHI 1066's GHI-MD, with GHI 3950's wiki-agent bringing your edits back", whose text is in the walk-document `nedlern@ned-box:/home/nedlern/agents/ned-box-helper/docs/walk/ned-box-helper-open-items-approval-walk-2026-11-26.md`. Item 35 recorded the proposal here; it decided none of the open questions below. This proposal replaces the earlier suggestion that Obsidian open the master files in the ned-box clone through the SMB mount. In the proposal:

- Obsidian opens a copy of the relevant Markdown files on main, not the master files on main.
- A program notices when the user edits the copy and hands each edit to the wiki-agent, the agent-seat that GHI [Wiki-agent: an interactive agent-seat that keeps the project wiki, `docs/nedsnodes-wiki/`, current](https://github.com/nedsnodes/nedsnodes/issues/3950) designs. The wiki-agent carries the edit into the master file by "the usual rules", in the user's words, such as making each change through a pull request that merge-lane-2 reviews; the paragraph "Decided" below says whether the change comes back to him for approval. It asks the user, as in resolving a merge conflict, when it cannot reconcile the edit with the master file.
- A wiki home page gives a short overview that guides a reader to the right part of the wiki or of the rest of main.

Item 35 gave this reason for the copy: the user's edits never skip review, and a half-finished edit never lands on main. Its cost is a second copy, which a program must refresh from main and compare with what the user wrote.

GHI 3950's wiki-agent is designed but not built: it has three parts the user approved on 2026-11-20, and no agent-seat directory for it exists under `/home/nedlern/agents/` on ned-box (checked 2026-11-30). It changes files only through its own pull requests (GHI 3950, Part 2). GHI [Two more guide-agents: wiki-guide-agent for the wiki, and agent-instructions-and-hooks-guide-agent for how the project instructs and controls its agents](https://github.com/nedsnodes/nedsnodes/issues/2266) designs the wiki-guide, which answers other agents' questions about the wiki and changes no page; it is the wiki-guide the user remembered, and has no part in carrying his edits back.

Decided (user-ruled 2026-12-01, walk-minutes `nedlern@ned-box:/home/nedlern/agents/ned-box-helper/docs/walk/ned-box-helper-open-items-approval-walk-2026-11-26-minutes.md`, line 325): what a page says after an edit the user sent from his Obsidian copy is approved by him, so no agent asks him to approve it again. The agents and programs that carry the edit to main still check it, and may question or decline it. A change they make to his text, such as fixing a mistake in it, is judged by `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md` as any agent's change is, with no exception of its own.

## Open questions for the user

None of these is decided.

1. Whether the user is taking this on now. GHI [Hierarchical, cross-linked wiki, and a wiki-agent to build it and keep it current](https://github.com/nedsnodes/nedsnodes/issues/2709) records, in its item 3, that the wiki is restructured first and this GHI waits until he takes it up; his words of 2026-11-30, "I think what this actually needs is for us to put the wiki together and get it running in obsidian", may be that.
2. Whether the one documentation tree is still wanted, now that the copy Obsidian opens can gather Markdown files from anywhere on main. If it is: where the tree's root is, `docs/` itself or a renamed directory; whether "wiki" stays a word, for example for the durable background pages, or goes; and which directories the instruction-file guard treats as ones the user reviews, once the wiki is no longer its own directory: all of the tree would also cover the GHI-MDs and drafts, and none would drop the pages he reviews today.
3. Which Markdown files the copy holds, "almost every MD file we use" in his words, and whether it also holds what he called "perhaps prose snippets", a phrase whose meaning he has not yet said.
4. Where the copy lives, on the Mac or on ned-box, and whether Obsidian's `.obsidian` settings directory lives in it and is kept across refreshes; how often a program refreshes it from main; and what a refresh does to an edit of his that the wiki-agent has not yet carried back.
5. How the program tells which files he edited, created, renamed or deleted in the copy; when it counts an edit as finished and hands it over, such as on a command of his or after a set time with no further change; and what it hands the wiki-agent for each edit, such as the copy's version beside the version of main the copy was made from.
6. Which agent carries back an edit to a file outside the wiki, such as a skill or a GHI-MD, since he wrote "the appropriate agent". GHI 3950's open question 3 asks which files the wiki-agent's charge includes, and its open question 9 how a request reaches it.
7. What the wiki-agent puts to him, in an approval-walk as `CLAUDE.md` requires, when it cannot reconcile an edit.
8. Whether the wiki home page he asked for is the home page that GHI 2709's restructure adds, which links every folder and page of the wiki, or a separate page that also guides a reader into the rest of main.

## Next action

Put the eight open questions to the user in an approval-walk, question 1 first. If he is not taking this on now, end the approval-walk there and leave this GHI waiting. If he is, plan the work from his answers, with every step that needs no judgment in code, as `CLAUDE.md`'s code-prompt-code rule says: the copy and its program, which can hand edits over only once the wiki-agent runs; the wiki-agent's part, which GHI 3950's open questions also shape; and, if question 2 keeps it, the move to one tree as one pull request that changes every path at once, landed after GHI 2709's restructure and when no open pull request changes a file under `docs/nedsnodes-wiki/`.
