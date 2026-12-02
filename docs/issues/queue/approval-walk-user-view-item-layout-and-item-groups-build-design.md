---
issue: "[Approval-walk items keep agent detail on marked lines that the user's view leaves out](https://github.com/nedsnodes/nedsnodes/issues/2390)"
kind: design
---

# Approval-walk upgrade: one user view, item 16's layout, item groups — build design

This design covers one pull request, the combined walk upgrade. It builds GHI 2390, the user's view of an item. It folds in three open pull requests and two of maintenance-master's tasks, and it builds three rulings. The user gave them as items 15, 16 and 17 of the approval-walk `fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28`. In this design, "item 15", "item 16" and "item 17" always mean that walk's items:

- Item 15: the closing line names each choice. It was settled on 2026-12-01 from the user's earlier rulings.
- Item 16: "Lay out what you see of each item as the problem, the fix I recommend, then each choice in its own section". Approved 2026-12-01 20:48Z and marked important.
- Item 17: "Group related items in a walk, and give each group its own fast read and a short opening". Approved 2026-12-02 05:08Z.

All three rulings are in that walk's minutes, `nedlern@ned-box:/home/nedlern/agents/fleet-restart-at-login/docs/walk/fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28-minutes.md`, lines 204-244. On 2026-12-01 at 18:35Z the user asked for one combined pull request instead of several small ones.

The branch is cut from current `origin/main`. It carries the code of PR 5475 and PR 5601, re-fitted to main, rather than building on either branch.

## The problem

The user reads walk items whose decision is buried under bookkeeping: tag lines, pull request histories, full walk names and file paths. He types E (explain) to get a clear version. By item 20 of a walk, he has forgotten item 1, because related items are scattered through it. Three pull requests each fix one part of this. They conflict with each other and with main.

## What is folded in, and what is dropped

| Source | Kept | Dropped or changed |
|---|---|---|
| [PR 4598, "walk-me-through: leave the #approval_walk_item_ tag lines out of what the user is shown"](https://github.com/nedsnodes/nedsnodes/pull/4598) | Tag lines are left out of what the user sees. | It filters out every `#approval_walk_item_` line, which would also hide PR 5475's option lines. The user view below replaces that filter. |
| [PR 5475, "Walk items end in option lines a program writes, answered A, N or C, with G to go on"](https://github.com/nedsnodes/nedsnodes/pull/5475) (draft) | Kept: the option-lines writer. The writer ends an item's option lines with a stamp, an HTML comment holding the SHA-256 of those lines, and the walk check program refuses option lines whose stamp does not match. Kept: its rule that a keep-as-is recommendation is written once. Kept: N answers "keep as is", and G goes on past an item that asks no decision. | Changed: C, the creative alternative, becomes B, bold, as item 9.2 of reboot-test's open-items walk ruled. Added: S, simpler. Replaced: its closing line, `A approve · N do nothing · M more responses`, gives way to item 15's line. |
| [PR 5601, "Walk closing line: the walk check program prints it finished and the Stop hook compares it"](https://github.com/nedsnodes/nedsnodes/pull/5601) (draft) | The program prints the finished closing line, and the Stop hook refuses any other line. | Its wording, `A approve: … · D disapprove: …`, gives way to item 15's line. |
| maintenance-master's task #1241, which exempts the option lines from PR 4598's filter | Nothing is left to build. | The user view renders option lines as choice sections instead of filtering them, so no exemption is needed. |
| maintenance-master's task #1097, item 71 of reboot-test's 2026-11-22 walk, approved 2026-11-26 | Agents mark headings with `#approval_walk_summary_item#` and `#approval_walk_revised_item#`, instead of the words "summary" and "revised". The check program's `SUMMARY_HEADING` pattern and the item finder's revised-heading pattern read the hashtags as well as the old words. | The user view strips both hashtags from the heading it shows. |

When this pull request opens, PR 4598, PR 5475 and PR 5601 are closed. Each gets a comment naming the new pull request.

## One item, two views

Each item in the walk-document holds two kinds of lines:

- Agent lines open with a hashtag the walk check program knows: `#approval_walk_item_in_category_…`, `#approval_walk_item_waits_on`, `#approval_walk_item_group…`, `#not_asked_…`, `#case_against`, `#new…`, and the option lines with their stamp.
- User lines are everything else.

Agents and code read the whole item. The user sees only the user view. The walk check program refuses a line that opens with `#approval_walk_` and names no hashtag it knows, because a mistyped tag would otherwise show to the user as text.

One function in the walk finder module, `walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py`, builds the user view: `approval_walk_item_user_view(document, number)`. It returns Markdown, in this order:

1. The heading, with any heading hashtag stripped.
2. The user lines: the problem, the fix, the real case, and how the fix works.
3. One section for each choice, built from the option lines and separated by `---`, as "Item 16's layout" below says.
4. The closing line.

Two programs show it:

- The page builder renders the user view as the item page. The page also drops the walk's full name from its eyebrow, the small line above the heading, and from the browser tab title, which becomes the item's heading.
- The walk check program's `approval-walk-waiting-item-cold-read-fast-read` step prints the user view when it hands an item over. The agent pastes it into the chat unchanged, so the chat and the page show the same text.

## Item 16's layout

The agent writing the item writes the user lines:

- The problem, then the fix the agent recommends, in two or three sentences.
- One real case, or a plain statement that it has never happened.
- How the fix works.
- One line on an earlier ruling of the user's, only when the item overturns it.

Item 16 aims at sentences of about 20 words and about 300 words for the whole user view, choice sections included. The walk check program counts the user view's words and its longest sentences, and gives both counts to the item's cold-read-fast-read. It sets no hard limit, because the user said "about".

The walk check program also finds pull request numbers, task numbers, file paths and command lines in the user lines, by pattern, and gives the list to the cold-read-fast-read. The cold-read-fast-read judges which of them the user needs in order to decide.

The option-lines writer from PR 5475 writes each choice. For each choice it takes a short name for the closing line, a sentence saying what the choice does, and a Why and a Why not:

- `--recommendation`, A. Its Why and Why not are measured against keeping things as they are.
- `--do-nothing`, N, keep as is. It takes no Why or Why not, because A's are already measured against it.
- `--bold`, B. Optional, only when a good one exists. Its Why and Why not are measured against A.
- `--simpler`, S. Optional, only when a good one exists. Its Why and Why not are measured against A.

The writer refuses A, B or S without a Why and a Why not.

When the recommendation is to keep things as they are, the writer writes one section, "A and N, keep as is", and B or S may still follow. That item's closing line has no N.

The user view renders the sections as `**A, the recommendation:**`, `**N, keep as is:**`, `**B, bolder:**` and `**S, simpler:**`. The walk check program refuses an item that asks a decision and has no stamped option lines.

Items already written with plain `Recommendation:` and `The alternative:` lines are still read, as PR 5475 reads them today. The user view shows them as an A section and an N section. An agent rewrites such an item with the writer when it next revises it.

The new hashtag names, `bold` included, go to the new-name-propose-and-check-fresh-agent before the pull request opens.

## Two cold-read-fast-read rounds and the E-question

The `approval-walk-waiting-item-cold-read-fast-read` step gives the cold-read-fast-read the user view, not the raw item, so it no longer asks for paths that belong on agent lines; this is GHI 2390 part 4. The step adds one question to the prompt: "What would an E rewrite of this item add for the user?"

Every item gets exactly two rounds:

1. The step runs round 1 and waits until each of its findings has an outcome. When round 1 has no findings, its outcomes are trivially complete.
2. The step runs round 2 on the revised item, even when no facts changed.
3. The step hands the item over once each round-2 finding has an outcome. Round 2's findings never start a round 3.

The round number is kept in the item's cold-read-record. When the record is missing, the step counts the item as having no round yet.

## Groups

**The tag.** The agent that adds an item writes the agent line `#approval_walk_item_group <group name>`. It reuses an existing group's name when the subjects match, or names a new group. When it names a new group, the step lists the walk's existing group names, so a mistyped name is caught. An item with no group line is a group of one.

**The order.** The walk check program first orders items as it does today: by waits-on lines, then category, then first-entered date. It then keeps each group together:

- A group takes the position of its best-ranked item.
- Once the walk shows a group's first item, it shows the rest of that group before any other group.
- Waits-on lines between groups decide the order of the groups.
- The program asks the agent only when those lines form a cycle that no order can satisfy.

A deferred item, or an item that waits within its group, follows today's rules for the order inside the group.

**The opening.** The agent writes a group's opening as an unnumbered item that asks no decision. Its heading is the group name, and it carries the agent line `#approval_walk_item_group_opening <group name>`. The program places it before the group's first item. The walk-me-through skill already says an item that asks no decision "is shown in the same message as the next item that asks for one". So the opening needs no new display code.

Before the program hands over a group's first item, it refuses three cases:

- A group with two or more unanswered items and no opening.
- An opening for a group with fewer than two unanswered items.
- An opening that names no existing group.

**The group's cold-read-fast-read.** Before the step hands over a group's first item, it runs one cold-read-fast-read on the user views of the opening and of every item in the group, in order, with `---` between them. The prompt asks whether each item makes sense to a reader who has seen only this group. Each finding must name one item of the group. The step refuses to hand over the first item until every finding has an outcome. A group of one has no group cold-read-fast-read; its item's own two rounds stand in. The group read is not one of an item's two rounds.

## The closing line

The walk check program prints the closing line from the option lines' short names, as PR 5601 does:

`[Item N of M, <heading>](<page link>) · A: <short name> · N: keep as is · B: <short name> · S: <short name> · M more`

B and S appear only when the item has them. M shows the user every other answer he can give, as it does today.

The Stop hook refuses a closing line that differs from the printed one. For an item without stamped option lines, it accepts today's line.

The short-answer hook reads A, N, B, S, G and M. It reads D as N in every walk, because earlier items were shown with D. S replaces the O codes used today for a simpler option that had no letter.

## Steps that need judgment

Code does everything else in this design. The agent does only these steps:

- Writing the user lines.
- Deciding whether a good bold or simpler option exists, and writing each option's text.
- Choosing an item's group, and writing the group's opening.
- Deciding whether each cold-read-fast-read finding holds.

## Files

All under `nn-systems/skills/walk-me-through/` unless a path is given:

- `walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py`: the user view, the known-hashtag list, the option-line, group and heading hashtags.
- `walk-me-through-approval-walk-item-option-lines-write.py`, new, from PR 5475: `--bold` and `--simpler`, and a Why and a Why not.
- `walk-me-through-approval-walk-item-page-html-build-from-walk-document.py`: renders the user view, and drops the walk name from the page.
- `walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`: the group order, the group checks, the group cold-read-fast-read, the two rounds, the counts and pattern list given to the cold-read-fast-read, the user view printed at handover, and the closing line.
- `walk-me-through-agent-reply-to-user-not-ending-with-waiting-item-closing-line-refusal-stop-hook.py`, `walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook.py`, `walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py` and `walk-me-through-user-alert-insert-as-unnumbered-item-after-waiting-item-and-record-in-walk-minutes.py`, with their tests under `tests/`.
- `.claude/skills/walk-me-through/SKILL.md`: the "Each item", Style and closing-line sentences, and one new sentence on groups.
- `docs/nedsnodes-wiki/nedsnodes-hashtag-glossary.md`: the new hashtags.

## Tests

Each refusal this design adds gets a test that causes it:

- an unknown `#approval_walk_` tag;
- an item without stamped option lines;
- an A, B or S choice without a Why or a Why not;
- each of the three group checks;
- a cycle of waits-on lines between groups;
- a group finding that names no item of the group;
- a missing cold-read-record, which counts as no round yet.

## Task #941's three walk-presentation candidates

1. **Short ruling citations, and no pull request histories or task numbers in the item.** Item 16 covers this: an earlier ruling gets one line, only when the item overturns it, and histories are left out. Build it. The pattern list above catches histories left in the user lines. Where a ruling's full citation goes waits on Decision 1 below.
2. **Show only the decision in the terminal message, and the background on the page alone.** Item 16 settles this the other way: the chat and the page show the same user view, of about 300 words. Not built, and not a new walk item.
3. **A short walk title in place of the walk's full name on the page.** Item 16, with the user's 2026-12-01 18:35Z direction that bookkeeping agents need is left out of what he sees, covers this. Build it: the page drops the walk name, so no short title is needed.

## Decisions the user must make

1. **Where file paths, commands and full citations go.** user-interaction-master proposed this sentence for the walk-me-through skill, and the user has not seen it: "Write in plain words what the item changes and why; keep file paths, file lists, commands and code names out of the item unless the user must open or run one to decide, and put them in the walk-minutes." Item 16 has the user view hide agent lines, but it does not say where such detail goes. This needs its own walk item, before the SKILL.md sentences are written. Its recommended answer puts the detail on agent lines in the walk-document, not in the walk-minutes, so the agent that builds the approved work finds it next to the item. The code above does not depend on the answer.
2. **The SKILL.md sentences.** The instruction-file guard protects this file. The sentences this pull request changes go to the user word for word before the pull request is marked ready.
