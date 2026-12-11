---
kind: design
status: draft, waiting for the user's answers to its open decisions
---

# The approval-walk system: one design from every user ruling

This design covers the whole approval-walk system: how an item is written, what the user sees, how he answers, when an item settles without him, how items are ordered, and what is recorded. It replaces rules that were changed one walk at a time. The user asked for it on 2026-12-02 at item 38 of AW26: "collect all of these things into one correct walk design, and then implement that". He wanted it made "to work with all the systems that the walks depend on", as "one kind of atomic thing".

It takes in the draft of [PR 6349, "Walk upgrade build design: one user view, item 16's layout, item groups"](https://github.com/nedsnodes/nedsnodes/pull/6349), and copies that draft's decisions into the sections below. A reader needs no other design file.

## How to read this design

- Each decision cites the user-ruling it rests on, as a walk short name, an item number and a date (UTC). "Walks cited" at the end gives each short name's walk.
- Three inventories, written 2026-12-02, back this design. All three are in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/agent-instructions-editor/walk-design-inventory-2026-12-02/`. `rulings.md` holds the user's words for each ruling. `open-pull-requests.md` holds the open walk pull requests, and `dependents.md` holds everything that reads walk files.
- An item settles when the walk decides it without showing it to the user.
- `SKILL.md` means the walk-me-through skill, `.claude/skills/walk-me-through/SKILL.md`. Its Style paragraph is `SKILL.md:36`. The goals page is `docs/nedsnodes-wiki/queue/nedsnodes-goals-and-philosophy-founding-statement-and-agent-working-principles.md`.
- Some rulings clash, and some things the user will see or feel have no ruling. For each, the design names an open decision, D1 to D18, and takes no side. "Open decisions" lists them, and each becomes one approval-walk item.
- Some internal choices have no ruling and change nothing the user sees or feels, such as a parser or a file name. "Proposals no ruling covers" lists them, so he can see each one.
- "Main" means origin/main f1012b648d. Line numbers in `SKILL.md` were checked at that commit.

## The problem

Between 2026-10-01 and 2026-12-02 the user made about 500 rulings on how walks work, in 147 walks. Twelve sets of those rulings cannot all be built as they stand.

Some approved rulings were never built. The cost rulings of 2026-11-26 and 2026-11-29 never merged. So main still rates a one-time cost weak, and items AW26 31 and 36 reached him. Other rulings were built, then lost when their pull request closed unmerged: PRs 2822, 3905, 4926, 5559 and 6628. Today 73 open pull requests are about walks. 17 of them change the item format, the answer letters or the settle rules. Of all the open pull requests that touch walk files, 36 conflict with main.

The root cause: each rule lives in up to four places, which drift apart. One is the walk-me-through skill's prose. One is the walk check program's code. One is the hooks' own copies of letters and patterns. The last is the lines agents write by hand in each item. Each agent-seat built a ruling into whichever place it reached first. Nothing tracked whether an approved ruling was ever built.

## Principles

1. One source for each rule. Each rule is written once, in code where code can hold it, and every reader takes it from there. The skill describes the rule and points to the code; it does not restate a list. This is CLAUDE.md's code-prompt-code rule.
2. One source for each text. Every text the user sees is written once, in the walk-document, and every view of it is built from that line. The user said this at AW26 37 (2026-12-02, message 20261202182036136746): the recorded item must hold everything he sees, plus tags and metadata, and never conflict with it.
3. The user sees decisions, not bookkeeping: FRL-S9 16 (2026-12-01).
4. A model is given only judgment. "Steps that need judgment" lists those steps; everything else is code.
5. Each approved ruling is built once, by this design's build. "Open pull requests" names, for each open pull request that builds a ruling separately, the section or decision it meets; its owner folds it in, merges it or closes it once that decision is answered.

## 1. The item: one record, two views

From PR 6349, resting on FRL-S9 15 (settled 2026-12-01 from his earlier rulings), FRL-S9 16 (2026-12-01), FRL-S9 17 (2026-12-02), HI31 6.2 (2026-11-01, agent-only marked lines left out of his view, GHI 2390) and AW26 37 (2026-12-02).

Each item in the walk-document holds three kinds of lines:

- Agent lines open with a hashtag the walk check program knows. Examples are `#approval_walk_item_in_category_…`, `#approval_walk_item_waits_on`, `#approval_walk_item_group`, `#not_asked_…` and the `#new…` marks. The advisor mark, `#approval_walk_text_changed_by_advisor#`, is one too (RT-OI 7, 2026-11-28; PR 5388). The user view leaves agent lines out. The walk check program refuses a line that opens with `#approval_walk_` but names no hashtag it knows, because a mistyped tag would otherwise reach the user as text.
- Option lines are written by the option-lines writer. They end in a stamp, an HTML comment holding the SHA-256 of those lines, and the walk check program refuses option lines whose stamp does not match. The item's `#case_against` line is one of them. The user view renders option lines as choice sections.
- User lines are everything else, shown as written.

One function in the finder module, `approval_walk_item_user_view(document, number)`, builds the user view as Markdown. It holds the heading with any heading hashtag stripped, then the user lines, then one section per choice, separated by `---`, then the closing line.

- The page builder renders the user view as the item page. The page drops the walk's full name from its eyebrow and from the browser tab title, which becomes the item's heading.
- The walk check program's waiting-item step prints the whole chat message from the user view: the group opening's view first when the item opens a group, then the item's. The agent pastes the printed message unchanged. To change what the user sees, the agent edits the walk-document and runs the step again.
- After a session-handoff, the successor's first waiting-item step rebuilds each open item's page from its user view and republishes it to the item's `#item_page` link. Today the agent does this from prose.

An item with neither option lines nor a `Recommendation:` line asks no decision. An item with both is refused.

### What the user lines hold

FRL-S9 16 (2026-12-01) sets the order:

- the problem, then the recommended fix, in two or three sentences;
- one real case, or a plain statement that it has never happened;
- how the fix works;
- one line on an earlier ruling, only when the item overturns it.

The heading summarizes the item. He said "The title ideally would be the summary of the thing" (FRL-S9 16, 2026-12-01 20:48Z). On main, the heading says what A does (`SKILL.md:24`).

How long the user view may be is D5. Where file paths, commands and full citations go is D17.

The walk check program finds pull request numbers, task numbers, file paths and command lines in the user lines by pattern. It gives that list to the item's fast read, which judges which of them he needs in order to decide.

### The option-lines writer

No agent writes `Recommendation:`, `The alternative:` or `#case_against` by hand. The option-lines writer, from PR 5475, writes them from the choices the agent gives it. Its rulings are RT-UND 67 (2026-11-26): a program writes the option lines, and the check refuses lines it did not write. FRL-S9 16 (2026-12-01) sets the choices. This ends the drift the AW26 38 audit found: items AW26 31, 36 and 37 left out `The alternative:`. And in AW26 36, the "Why not" he read named another cost than the `#case_against` line the program judged.

The writer takes these choices:

- A, the recommendation: a short name, what it does, a Why, a Why not, and the rating of the case against. A's Why not is the case against, written once. The writer writes it as the item's one `#case_against <rating>: <text>` line.
- N, keep as is. It takes no Why or Why not, because A's are measured against it.
- B, bolder, and S, simpler. Each is optional, written only when a good one exists (FRL-S9 16, 2026-12-01), with its Why and Why not measured against A.

When A recommends keeping things as they are, the writer writes one section, "A and N, keep as is" (FRL-S9 16 directions, 2026-12-01 18:35Z). B or S may still follow.

The writer refuses each of these:

- A without a Why or a rating;
- A rated weak or higher with no case-against text, or rated none with one;
- B or S without a Why and a Why not.

For a rating of none, it writes `#case_against none.`.

The ratings are none, weak, medium and strong. "Very strong" is gone: BL05 69.4 (2026-11-19, "We don't need very strong. Strong is good enough.") and AW26 8 (2026-11-27). PR 6349's writer still lists very strong. This design drops it, and carries PR 5845's refusal of it. Whether he sees the rating, and what A's section calls the case against, is D4.

When discussion settles on another choice, that choice becomes the recommendation. The old recommendation is removed from the revised item: RT-OI 8 (2026-11-28). It is kept only in the withdrawn copy, the `#### Withdrawn version N` section under the item. The writer makes that copy and rewrites the item itself when the agent names the new recommendation.

### Old-format items

Items already written with plain `Recommendation:` and `The alternative:` lines are still read. Their user view shows an A section and an N section, with A's Why not taken from the item's `#case_against` line. The walk check program refuses a revised version of such an item until the writer has rewritten it.

One shared reader per labelled line replaces today's several readings. The dependents inventory found three readings of `Recommendation:`. The finder's is unanchored and ignores case, the page builder's is case-sensitive, and the hooks' differ again. The shared reader matches a label only at the start of a line, after any list, quotation or emphasis marks. So the choice heading `**A, the recommendation:**`, which today's unanchored, case-blind finder would match, is not read as a `Recommendation:` line. The same reader serves `The alternative:`, `#case_against`, `Option N` and `Part N.`.

### New-text marks

Each choice that changes a document has a new text, marked on a line of its own:

- `#new`, what A adds;
- `#new_if_b` and `#new_if_s`, what B and S add;
- `#new_if_d`, what D, "do the alternative", adds on an old-format item.

Each mark has a multi-line form, as `#new` has `#new_start_N` and `#new_end_N` (MS2b 23, 2026-11-29). The finder's mark pattern reads every form, so the walk check program and the short-answer hook read the same lines. After the user answers, the check step fast-reads only the new texts of the choice he picked, before the answer takes effect. As on main, a finding that would change what the item decides goes back to him as a new item.

The user does not see the marks. His view shows each new text under its choice's section. NBH27 5.2.5.2 (2026-10-30) wanted the marks shown as words: "If you approve, the new text:".

Which marks exist follows D1.

### Parts

Parts stay when they make up one decision. He answers part by part, and an item holds at most five parts: FRL-S9 11 (2026-11-30), which replaced AR 38 (2026-11-25). The walk check program counts `Part N.` lines with the shared reader and refuses a sixth. His OC-HO 14 words (2026-11-23), "multiple part answers I don't like", are older, and FRL-S9 11 does not name them. Whether FRL-S9 11 settles them is D14.

A ruling sometimes decides only some of an item's parts, and the program should record that directly. MS2a 17 (2026-11-25) approved this. The PR 6203 family built it, and closed unmerged on 2026-12-01. Whether to build it again is D13.

### Heading hashtags

Kept from PR 6349, resting on reboot-test's 2026-11-22 walk item 71 (approved 2026-11-26; maintenance-master's task #1097): agents mark headings with `#approval_walk_summary_item#` and `#approval_walk_revised_item#` instead of the words "summary" and "revised". The walk check program's summary-heading pattern and the finder's revised-heading pattern read both forms, and the user view strips the hashtags.

### Revised items

The agent judges whether a revision changed what the item does or only its wording, as main does: BL22 5.5 (2026-11-23), which replaced a hook's text comparison. A revision whose case against is unchanged is not shown again: OC-HO 8 (2026-11-22), not yet built. The program compares the `#case_against` line with the shown version to apply OC-HO 8. When an item's proposed text has been revised three times, the program prints a brief for a fresh-agent: AR 33 (2026-11-24).

## 2. Answer letters and the closing line

### Letters

Five sets of letters are in play:

- Main: A, AO, Aa, D, Z, O2 and O3, E, O, R, M (`SKILL.md:24`, `:30`).
- RT-UND 68 (2026-11-25): A, N do nothing, C creative, G go on, M; D dropped.
- RT-UND 70 (2026-11-26): M and O go; S simpler.
- RT-OI 9.2 (2026-11-28): one letter for each answer:
  - A approve;
  - O approve as obvious, for AO;
  - C approve after an advisor check, for Aa;
  - N do nothing, with D an old alias;
  - B bold, for O3;
  - S simpler, for O2;
  - G go on, Z defer, E explain and R repeat the closing line;
  - H approve with high priority;
  - M more responses, which stays.
- FRL-S9 16 (2026-12-01) and his statement at AW26 38 (2026-12-02): A always; B and S only when good; N keep as is; O2 and O3 are gone.

He still typed "AA" for approve-after-advisor on 2026-12-02 (OC-RO 35), which the hook on main reads as Aa; D1 decides whether that stays.

The design builds one table of letters, in the finder module. Every place that lists letters is generated from it:

- the short-answer hook;
- the walk check program's answer flags;
- the closing line;
- the M line, which the hook prints when he answers M, listing the answers the closing line leaves out;
- the skill's list.

Which letters go in the table is D1. So is what D means on items shown before the change. PR 6349 reads D as N in every walk. On main, D means "do the alternative".

### Closing line

The walk check program prints the closing line, and the Stop hook refuses any other: AW26 19 (2026-11-29), which carries out BL22 20 (2026-11-25), as PR 5601 builds. Its wording follows FRL-S9 15 (settled 2026-12-01): each choice is named by its short name.

`[Item N of M, <heading>](<page link>) · A: <short name> · N: keep as is · B: <short name> · S: <short name> · M more`

B and S appear only when the item has them, and the letters follow D1. For an item without stamped option lines, the Stop hook accepts today's line.

## 3. The case against and what it costs

Every item that asks a decision carries one rated case against, which the program records beside his answer: OD26 3.4 (2026-10-27).

Four positions on rating cost conflict:

- Weak: OD26 5.1 (2026-10-27) rates length, work, time and delay weak; main's example at `SKILL.md:36` agrees.
- Weak at most: MOV2 7 (2026-11-29). Its PR 5559 closed unmerged.
- None: OI22 24 (2026-11-26) rates a case that names only one-time work none, as one rule in the program. AW26 20.2 (2026-11-29) rates fast code none and drops the `weak-cost-only` row. His AW26 36 statement (2026-12-02) says one-time costs are ignored.
- Allowed but bounded: his D on CRSR 4.2 (2026-10-28) keeps cost as an allowed case, "not an unlimited pass". AW26 21.2 (2026-11-29) prices recurring tokens: none up to 5M a month, medium above that, strong above 100M.

Which holds is D2.

Two more approved rulings rate a case none, and wait on D2:

- OI26 14.2 (2026-11-28): a case that names only information where its reader can already find it rates none (PR 5399). A cold read found that the wording also covers places the reader cannot reach. AW26 has two unshown items on it: "Rate none a case against that names only information its reader can already reach" and "Say in the Style paragraph that a case against rated none settles the item unseen, and print every rule for rating none in one place".
- BL05 62.2 (2026-11-19): "reader may miss a passage" rates none.

Once decided, the rule lives in one place: the rating rules the walk check program prints at its waiting-item step, which PR 4989 begins to build. The skill's Style paragraph points there and gives no example of its own. Today PRs 4989, 5399 and 5845 all change that one paragraph.

Where a rating follows from a number, code computes it. For a recurring cost, the agent gives the writer an estimate of tokens a month. The writer computes the rating from D2's rule and refuses a given rating that disagrees.

## 4. When an item settles without him

### Where the list lives

Today the kinds of item that settle are listed in `NO_ANSWER_CASES` in the walk check program. Four documents cite a SKILL.md paragraph that no longer holds them:

- goals principle 8;
- line 38 of the approval page, `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md`;
- agent-instructions-editor's seat-brief;
- `SKILL.md:42`.

In this design `NO_ANSWER_CASES` is the one source, and each citing document names the program's `--help` section. A test checks that each cited section exists and that no document copies a row. Whether the kinds are numbered exceptions on the approval page, or a table kept in the program alone, is D16. BL05 17.3 (2026-11-08) approved numbered exceptions on the approval page, cited by number, with a test, and its PR 2822 closed unmerged. AW26 37's audit found the kinds still a table. Today three open pull requests each claim "kind 9" (4912, 4949, and the GHI-MD in 5896), and PR 5900 adds "kind 10".

### Which items settle

The root cause AW26 37 found is in the agent, not in the rule. On main the program prints the settle rows, and the agent, busy with the whole walk, picks one. maintenance-master searched every walk-minutes file of the last 30 days. Of 45 items rated none that the user answered A or AO, 11 fit a settle row and were shown to him anyway, in 8 walks of 7 agent-seats. Items AW26 31 and 36 are two more.

AW26 37 version 5, which he has not answered, proposed that the program, not the agent, settle every item whose settle row it can decide from lines it already reads: the rating, the prerequisite line, a replaced pull request, a change that only adds a glossary term or hashtag. A judge would then see only the rest, and answer with one row name or SHOW, which the program checks. This is part of D15. Either way, the advisor call before an item settles stays (the 2026-10-21 ruling recorded in GHI 1809, on main). Which rows exist is D3.

Three decisions are open:

- D3, the rule itself. Main, OD26 3.4 (2026-10-27) and OD26 26.4 (2026-11-01) use a table of kinds with exceptions. BL05 83.4 (2026-11-21, approved) shows him an item only when it does one of five things: (1) adds or widens a rule, check, guard, hook, fallback, retry, job or setting with no cited failure; (2) edits `CLAUDE.md`, a `CLAUDE.local.md` or `~/.claude/settings.json`, widens permissions or turns off a guard; (3) changes what a user-ruling decides; (4) says he may have made a mistake; or (5) has a case against rated medium or strong. BL22's re-plan of 2026-11-23 dropped it after his OI22 1.5 words "dump this whole cost thing", which did not name it. BL22 21 (2026-11-25) builds no filter that predicts his answers. OI22 1.5 (2026-11-23) keeps today's rules. Within D3, there are two questions. Is guarded Markdown always shown to him? OD26 26.4 says yes; OD26 3.4 says no. Does every item rated none settle? G972 17.2 (2026-11-01) and AW26 37 version 5 say yes.
- D6, telling him about settled items. CRI30 3.1 (2026-10-30), ML2 7.4 (2026-11-02) and REF 44 (2026-11-10) list each settled item to him. M3-PD 3 (2026-11-25) says he does not want to know, and main follows it.
- D7, clarity rewrites. REF 71 (2026-11-19) settles them, and main follows it (`SKILL.md:42`), as do REF 19 (2026-11-07) and his RT-OI 19 and 24 remarks (2026-12-02). Against them is his 2026-10-17 ruling, cited at M2-1108 40: an agent cannot be sure a rewrite kept the meaning. REF 3 (2026-11-04) approved a meaning check of old and new passages. It was built on PR 3905's branch, which closed.

Who judges whether an item settles is D15. His AW26 37 statement (2026-12-02) asks for a spawned agent to judge weak cases, rather than the overloaded main agent. BL05 78.2 Part 5 (2026-11-21, approved, unbuilt) has claude-sonnet-5-5 judge whether an item "changes a ruling". BL22 21 builds no filter that predicts his answers. By AW26 21.2's scale, a judge call on every item costs about 14M tokens a month, which rates medium.

### Kinds already decided

These are kept whatever D3 says:

- the prerequisite row, at every rating: work that waits on a prerequisite is deferred without asking. M1-5877 1 (2026-11-30), on main by PR 5877;
- now over later: when agents recommend doing something now rather than later, he is for now. REF 42 and 44 (2026-11-09 and 2026-11-10), on main;
- closing a pull request that a newer one replaces: DM 15 (2026-11-30), PR 5900;
- adding a glossary term or a hashtag marker: HD 3.11.1 (2026-11-01), on main as kind 6;
- removing standing instructions that a hook, program, skill or other instruction already gives: CML 6 (2026-11-22), unbuilt, one of the three "kind 9"s (PR 4949);
- the row gate: SD 8 (2026-11-24). The program shows no item until every settle row it printed is run or declined with a reason (PR 4626).

### Rulings that age

The 90-day rule (OC-HO 11, 2026-11-23) stops the program citing a walk-minutes ruling once it is 90 days old. October's rulings begin to age out on 2026-12-30, and OD26 3.4 and 5.1 on 2027-01-25. So each settle rule this design builds is written into the program and the skill, which are standing documents and do not age out.

## 5. Order, groups and priority

### Groups

From PR 6349, resting on FRL-S9 17 (2026-12-02).

The agent that adds an item writes the agent line `#approval_walk_item_group <group name>`. It reuses an existing group's name when the subjects match, or names a new group. When it names a new group, the step lists the walk's existing group names, so a mistyped name is caught. An item with no group line is a group of one.

The agent writes a group's opening as an unnumbered item that asks no decision. Its heading is the group name, and it carries `#approval_walk_item_group_opening <group name>`. The program places it before the group's first item and prints it in the same message. Before it shows a group's first item, the program refuses three cases:

- a group with two or more unanswered items and no opening;
- an opening for a group with fewer than two unanswered items;
- an opening that names no existing group.

Before it hands over a group's first item, the step runs one fast read on the user views of the opening and every item of the group, in order. The read asks whether each item makes sense to a reader who has seen only this group. Each finding must name one item. A group of one has no group read.

A group takes the position of its best-ranked item in today's order: waits-on lines, then category, then first-entered date. Once the walk shows a group's first item, it shows the rest of that group before any other group. Waits-on lines between items of different groups order the groups; the program asks the agent only when they form a cycle. Whether a side question, a blocking item or a user-alert interrupts a group already under way is part of D8.

### Order

How items and groups are ordered is D8. These rulings meet there:

- Where an added item goes. REF 2 (2026-11-03) and M3-PD 2 (2026-11-25) put it just after the waiting item. REF 31 (2026-11-08), M3-CM 1 (2026-11-26) and main place it by category and date, with only his questions bumped.
- Blocking items. M2-1124 17 (2026-11-25) and AW26 22 (2026-11-30) show next an item that blocks an agent-seat's work (PR 6582). M1-BLK 2 (2026-12-02) says an item he put next stays ahead of one, and he is told once which work waits. The program records in the walk-minutes that he was told.
- Priority. RT-CI 10.1 Part 3 (2026-10-27) has no priority field, since bump does that job. Against it are `#high_priority` and "A, high priority" (RT-UND 9, 2026-11-23), the letter H (RT-OI 9.2), and M1-BLK 3 (2026-12-01): important items sort ahead of all others. OC-RO 36 (2026-12-02) and GHI 6356 want one priority system across GHIs, items, tasks and pull requests.
- Groups. FRL-S9 17 orders groups by the highest priority among their items.
- Approved work. He does not care what order approved work runs in (ML2 18, 2026-11-04).
- Side questions. AW26 23 (2026-11-30): code makes a side question the next item.
- User-alerts. The inserter adds an alert as an unnumbered item, and the order function places it.

Whatever D8 decides, one function of the walk check program computes the order from lines it already reads. No agent orders items by hand.

## 6. Fast reads before he sees an item

Every item gets a fast read before it is shown, as on main (`SKILL.md:28`). The read is given the user view, not the raw item, so it no longer asks for paths that belong on agent lines (GHI 2390 part 4). REF 65 holds that walk fast reads skip Question 4.

Two rulings pull apart:

- FRL-S9 16 (2026-12-01) asks for two rounds of fast read and rewrite per item. Each round asks "What would an E rewrite of this item add for the user?", meaning what the item would gain if he had answered E, explain.
- FRL-S9 2.5 (2026-11-29), GHI 2464 (ruled "ao" 2026-11-26) and TS25 5 (2026-11-26) want the next item to appear at once after an answer.

Both fit only if the rounds run ahead, while he answers the item before. PR 5035 builds that read-ahead. Whether to have two rounds with read-ahead, or one round without it, is D9. Under two rounds, the step keeps the round number in the item's cold-read-record and refuses a third round. A read made ahead is kept with the hash of the user view it read. If the item changed, or another item became next, the read is discarded and run again.

## 7. Item pages

Each item has a page built from the user view. It is published as a private artifact and linked from the closing line, as on main (`SKILL.md:32`). A session-handoff republishes the page to the same link.

Three questions are open, together D10:

- Whether pages exist at all. M2-1028 1 (2026-10-28, approved) stopped them for every agent-seat after pages popped up on his Mac. No later ruling reverses it by name, though every later one assumes pages exist: HI31 6.2 (2026-11-01), REF 67 (2026-11-18) and FRL-S9 16 (2026-12-01).
- Whether pages are deleted. CRR-OD 1.1 (2026-10-24), PA 3 (2026-10-27) and CRSR 8 (2026-10-29) delete them when the walk closes. AP 6 (2026-11-05) and CRR-AD 1 (2026-11-01 to 11-02) never delete them. PIOD27 3.1 (2026-10-27) reuses pages from a pool, and RT-OI 9.1 (2026-11-28) edits existing pages to stay within the artifact limit.
- Where they are hosted: claude.ai (AP 2, 2026-11-05), or the project's own password-protected server (FRL-S9 4.3; GHI 1186).

PR 5157's draft design, item pages answered on the page, is an input to D10.

## 8. Records: walk-minutes and the shared parsers

Kept as on main:

- the check and close steps write every answer line;
- the `#next_to_present`, `#item_page`, `#approval_walk_paused` and `#user_message_copied` lines;
- the copied-message Stop hook and its outcome rule: NDQ 3 (2026-11-23), PR 5672.

One module owns every minutes line format, and every reader takes the format from it:

- The standing-user-rulings store copies the answer-line pattern today, so it counts a refused answer as a ruling. It takes the pattern from the module instead, as GHI 4802 plans.
- The due-task hook keeps its own copy of `<open>`, the minutes' mark for an item deferred or raised and not decided. It takes it from the module.
- The idle sweep, the handoff-supervisor and the user-alert common module already read through the finder. They change only where a line they read changes.
- `#ruling_given` and `#held_on_ruling` are removed, because no program reads them (PR 6529).

G972 18.3.1 (2026-11-03) approved holding a walk as an ordered tree of items with one program making every change. The Markdown files would then be views of it. GHI 2505 plans that store. OI22 20 (2026-11-25) asked to make the walk tools good Unix citizens that pass JSON with schemas. This design keeps the Markdown files as the store. Whether the build moves to that store now is part of D12.

## 9. Closing a walk

Main's Closing section has the agent check loose ends itself (`SKILL.md:96`). Whether it runs a loose-ends audit skill, which PIU 32 (2026-11-26) asked for and which does not exist yet, or no audit (PIOD22 7, 2026-10-24; G783 62.2, 2026-11-19) is D11. PIR 46 (2026-12-02) adds a step at close: ruling-guide's code writes stale-sentence requests as tasks for agent-instructions-editor (GHI 2118 part 2).

An approved ruling that no task, branch or pull request builds is how AW26 37's cost rulings were lost. Whether the close step must record a build pointer for each approved item, or a daily check must list rulings that have none, is D18.

## 10. Approved rulings this design carries

Each ruling below was approved and is not on main. The list holds the rulings the rulings inventory marks unbuilt, never built, not on main or carried by a closed pull request; it may miss a ruling whose status the inventory left blank. The section named builds it; a ruling marked "waits on Dn" is built as that decision says.

| Ruling | What it decided | Where |
|---|---|---|
| RT-UND 67 (2026-11-26), RT-UND 72 (2026-11-26) | A program writes the option lines; choices are labelled by kind, never by number | §1 |
| RT-OI 8 (2026-11-28) | A rejected recommendation is removed from the revised item | §1 |
| RT-UND 31 (2026-11-26) | The skill stops repeating what the answer hook says, and he sees each removed sentence | §2, §11 |
| OC-HO 8 (2026-11-22) | A revision with an unchanged case against is not shown again | §1 |
| AR 33 (2026-11-24) | A fresh-agent brief after three revisions of a proposed text | §1 |
| NBH27 5.2.5.2 (2026-10-30) | New texts shown as words, not marks | §1 |
| MS2b 5 (2026-11-27), MS2b 30 (2026-11-30) | One writing guide; the Style paragraph points to it | §11; its opening-with-the-gist rule meets FRL-S9 16's order, problem first |
| BL22 20 (2026-11-25), AW26 19 (2026-11-29), FRL-S9 15 | The program prints the closing line; the Stop hook compares it | §2 |
| AW26 8 (2026-11-27), BL05 69.4 (2026-11-19) | Very strong goes | §1 |
| OI22 24, AW26 20.2, AW26 21.2, OI26 14.2, BL05 62.2 | Cost and information ratings | §3, waits on D2 |
| BL05 83.4 (2026-11-21), BL05 78.2 (2026-11-21) | Five points; a model judges "changes a ruling" | §4, waits on D3 and D15 |
| BL05 17.3 (2026-11-08), BL05 31 to 34 (2026-11-10 to 11-11), BL05 32 | Numbered exceptions on the approval page; exceptions 14 to 16 narrowed; exception 18 | §4, waits on D16 |
| SD 8 (2026-11-24) | The row gate | §4 |
| DM 15 (2026-11-30), CML 6 (2026-11-22) | Kinds for a replaced pull request and for removed duplicate instructions | §4 |
| AW26 22 (2026-11-30), M2-1124 17, M1-BLK 2 and 3 | Blocking items and important items in the order | §5, waits on D8 |
| AW26 23 (2026-11-30), RT-OI 1 (2026-11-26) | A side question becomes the next item, in code; a re-ask of the waiting item passes the question check | §5 |
| FRL-S9 16, FRL-S9 17 | Two rounds of fast read; groups | §5, §6, waits on D9 |
| GHI 2464 ("ao" 2026-11-26), TS25 5 | Next item at once | §6, waits on D9 |
| MS2a 17 (2026-11-25), BL05 42 (2026-11-13) | A ruling that decides some parts; `--already-decided` records which choice a ruling chose | §1, waits on D13 |
| FRL-S9 11 (2026-11-30) | Parts as one decision, answered part by part | §1 |
| REF 3 (2026-11-04) | The meaning check for a shortened approved sentence | §4, waits on D7 |
| REF 40, 41, 43, 50, 51, 62.1, 62.2 (2026-11-08 to 11-18) | Rulings built only on PR 3905's branch: close-step order, advisor failures, one decision per turn, the new-reader assumption, Z before the summary item | §11 |
| BL05 26.1, 26.2, 35 (2026-11-09 to 11-12) | Heading numbering wording, the fast-read clause, category lines under each heading | §11 |
| PIR 46 (2026-12-02) | Ruling-guide stale-sentence tasks at close | §9 |
| RT-OI 7 (2026-11-28) | The advisor mark as a hashtag | §1 |

Not carried, because a later ruling replaced them: RT-UND 68's C and RT-UND 70's C, replaced by B (RT-OI 9.2); BL22 3.2's hook comparison, replaced by BL22 5.5. MOV2 7 and OD26 5.1 are not listed either way: they are positions in D2.

## 11. What else must change with it

Each dependent below changes in the same build, because it reads a format or a list that this design changes. The source is `dependents.md` in the inventory folder. The walk programs and hooks are in `nn-systems/skills/walk-me-through/`: the finder module is `walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py`, and the walk check program is `walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`.

| Dependent | What changes |
|---|---|
| The finder module, the walk check program, the page builder, the short-answer hook, the three walk Stop hooks, the user-alert inserter, the pending-alerts hook and the title search, with their 12 tests | The user view, the letters table, the shared line readers, the settle list, the order function |
| The walk shipper and the checkout lookup | Only if the file roles change |
| The standing-user-rulings store | Takes the answer-line pattern from the module |
| `scripts/agent-seat-due-task-raise-hook.py` | Takes `<open>` from the module |
| The idle sweep (`scripts/agent-seat-idle-sweep-verdicts-print.py` and its judge) | Its reading of `#next_to_present` and item numbers, if numbering changes |
| `nn-systems/handoff/handoff-supervisor.py` and its test | Its successor prompts, which name the page and closing-line rules |
| `nn-systems/general-tools/user_alerts_pending_and_claimed_files_write_claim_release_and_delete__common.py` | Only if the `#user_alert` line changes |
| `nn-systems/cold-read/cold-read-fast-read.py` | Only if the `__draft.md` name changes |
| `scripts/clean-worktrees.py`, `scripts/design-ghi-md-approval-walk-minutes-and-cold-read-records-user-turns-with-file-and-line-extract.py`, `scripts/locate-user-approval-by-question-subject.py`, the emergency-stop hook | Read loosely; checked by their tests |
| `.claude/skills/walk-me-through/SKILL.md` | Rewritten to describe this design, pointing to the code for every list. The changed sentences go to the user word for word before the pull request is marked ready, as RT-UND 31 asks. A script lists each removed or changed sentence, for those walk items |
| `.claude/skills/cold-read/SKILL.md` step 9 | Follows D2 and D3 for its declined findings |
| `.claude/skills/explain/SKILL.md` | Its 300-word cap follows D5 |
| `.claude/skills/handoff/SKILL.md`, `nn-systems/handoff/handoff.system.design.md` | Republish and resume rules, following D10 |
| `docs/nedsnodes-wiki/nedsnodes-glossary.md` | An entry for each answer letter, the closing line and the item page. **user-alert** no longer says the alert becomes the next item |
| `docs/nedsnodes-wiki/nedsnodes-hashtag-glossary.md` and its test | New, renamed and removed hashtags |
| The approval page line 38, goals principle 8, agent-instructions-editor's seat-brief | Name the program's settle list, as D16 decides |
| overall-cleanup's seat-brief, area 2 | Unchanged while `#next_to_present none, closed` stays |
| GHI-MDs 1809, 2390, 2464, 3896, 4802, 6356, 1518 and 5472, and the others the inventory lists | Edited by edit-GHI to record what this design decides, or closed as built |
| `.claude/settings.json` | Only if the build merges the walk Stop hooks |
| Mac seat-briefs and the Mac clone | Not inventoried. The build pull request's description lists every answer letter, hashtag and `SKILL.md` citation it removes; before it merges, the Mac's agent-instructions editor searches the Mac's seat-briefs and clone for each one and fixes what it finds |

## 12. Open pull requests

`open-pull-requests.md` in the inventory folder sorts them into four classes: (1) an independent fix; (2) one that carries a ruling the design needs; (3) one that changes the item format, the answer letters or the settle rules; (4) a stale one or a duplicate. Each class 2 or 3 pull request below meets the section or decision named. Once that decision is answered, its owner folds it into the build, merges it as it is, or closes it. This design closes none of them by itself. When the close step records an answer to a D-item, it writes a task for each owner the table names.

| PR | Owner | Meets |
|---|---|---|
| 4989 | agent-instructions-editor | §3, D2 |
| 5035 | cold-read-improvement | §6, D9 |
| 5399 | cold-read-improvement | §3, D2 |
| 5845 | agent-instructions-editor | §1, very strong; carried as approved |
| 6349 | agent-instructions-editor, handed over by agent-behavior-master on 2026-12-02 | this design replaces its draft |
| 4455 | unknown (Mac) | §2, D1: no-decision sub-steps refuse Z and O |
| 4598 | agent-instructions-editor | §1: the user view replaces its filter |
| 4604 | agent-instructions-editor | §6: the fast read is given the user view |
| 4626 | unknown (Mac) | §4: the row gate (SD 8) |
| 4912, 4949, 5896 | agent-instructions-editor, unknown (Mac), unknown (Mac) | §4, D16: "kind 9" three times |
| 4933 | unknown | §1: the shared mark reader |
| 5043 | ned-box-helper | §4, D3: the adds-nothing row's wording |
| 5388 | reboot-test | §1: the advisor hashtag |
| 5475 | reboot-test | §1, §2, D1: the option-lines writer |
| 5601 | agent-instructions-editor | §2: the printed closing line |
| 5900 | agent-instructions-editor | §4, D16: kind 10 |
| 6521 | reboot-test | §4: how a settle is recorded |
| 6529 | reboot-test | §8: removes `#ruling_given`, which nothing reads |
| 6549 | reboot-test | §5: the question check and the side-question command (RT-OI 1); its rating list ties to 5845 |
| 6582 | agent-instructions-editor | §5, D8: blocking items next |
| 5157 | fleet-restart-at-login | §7, D10 |

Duplicates the inventory found: 5275 (merged as 6517), 5337 (merged as 5352), 5529 (of 5475), 5711 (of 5035), 5886 (of 5845) and 6297 (of 5900). Each owner closes its duplicate.

The 44 class-1 pull requests are independent fixes and keep merging. Whether the pull requests above are held while he answers this design's items is decided by AW26 38, not by this design.

## 13. How it is built

He asked for "one kind of atomic thing" (AW26 38, 2026-12-02), and on 2026-12-01 at 18:35Z for one combined pull request instead of several small ones (FRL-S9 16 directions). OI22 20 and 21.2 (2026-11-25) approved rebuilding the skill and its programs from one extracted rule list. Codex and Claude would each rebuild it on their own, from a state-machine diagram, and both results would run on real walks and must match. This design's sections and its table in §10 are that rule list. CLAUDE.md asks for one topic per pull request, and lets changes be one topic when one cannot land without another. Most of this design cannot land in parts: the user view, the option-lines writer, the letters table and the shared readers each change every walk program at once.

D12 asks:

- whether the build is one pull request or a short stack in a fixed order (readers and letters first, then settle rules, then order and groups, then pages);
- whether it follows OI22 20 and 21.2's independent rebuild;
- whether it moves the walk to the ordered-tree store of G972 18.3.1 (§8) now, or keeps the Markdown files as the store;
- which agent-seat owns the walk tools: cold-read-improvement (SD 16, 2026-11-25), agent-instructions-editor (SD 1, 2026-11-24; DM 15's item text, 2026-11-30), or agent-behavior-master, which drew PR 6349 and handed it to agent-instructions-editor on 2026-12-02.

## Files

From PR 6349, widened. All under `nn-systems/skills/walk-me-through/` unless a path is given:

- `walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py`: the user view, the letters table, the shared line readers, the known-hashtag list and the minutes line formats.
- `walk-me-through-approval-walk-item-option-lines-write.py`, new, from PR 5475: the option-lines writer.
- `walk-me-through-approval-walk-item-page-html-build-from-walk-document.py`: renders the user view.
- `walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`: the order and group checks, the fast-read rounds, the settle rows, the printed chat message and closing line.
- The three walk Stop hooks, the short-answer hook, the user-alert inserter, and their tests under `tests/`.
- The other files §11 lists.

PR 6349 also answered task #941's three presentation candidates: short ruling citations with no pull request histories in the item (built, by FRL-S9 16); the decision alone in chat with the background only on the page (not built: chat and page show the same user view); and no walk name on the page (built).

## Proposals no ruling covers

These are internal choices with no ruling. Each changes nothing he sees or feels, and he approves them with the design:

- One letters table in code, from which every reader is generated (§2).
- One shared reader for each labelled line, and one module for every minutes line format (§1, §8).
- One function for the order (§5).
- Computing a rating that follows from a number (§3).
- Code doing fixed steps that the cold-read-fast-read of this design's draft found left to agents: the withdrawn copy, the handoff republish, the owner tasks after a D-item, and the SKILL.md sentence list.
- Two refusals that enforce rulings already made, with no failure cited: the five-part limit (FRL-S9 11) and the two-round limit (FRL-S9 16). He may drop either.
- Removing `#ruling_given` and `#held_on_ruling`, which no program reads (PR 6529).
- The design's file: drafted at `docs/issues/queue/approval-walk-one-design-from-every-user-ruling.system.design.md`, a draft place, and moved on approval to `nn-systems/skills/walk-me-through/walk-me-through.system.design.md`, beside the code it describes, named as `nn-systems/cold-read/cold-read.system.design.md` is.

No other guard is proposed. The inventory found that nothing checks the item pasted in chat against the walk-document, but found no case where they differed. So this design adds no check for it: the program prints the message, and the agent pastes it.

## Steps that need judgment

Code does everything else. A model does only these steps:

- writing an item's user lines: the problem, the fix, the real case and how it works;
- deciding whether a good bold or simpler choice exists, and writing each choice and its new text;
- writing the case against A and rating it, by the rules D2 decides;
- judging whether an item settles, by whoever D15 names;
- choosing an item's group, and writing the group's opening;
- deciding whether each fast-read finding holds;
- reading a reply in his own words as an answer, or asking him when it is unclear;
- judging whether a revision changed what the item does or only its wording (BL22 5.5).

## Tests

Each refusal this design adds gets a test that causes it:

- an unknown `#approval_walk_` tag;
- an item that asks a decision with neither stamped option lines nor plain lines;
- each refusal of the option-lines writer, and a rating of very strong;
- an item with both option lines and plain lines, and a sixth part;
- a revised old-format item not yet rewritten by the writer;
- a third fast-read round;
- a stamp that does not match its option lines;
- each of the three group checks, and a cycle of waits-on lines between groups;
- a group finding that names no item of the group;
- a closing line that differs from the printed one.

These tests check what is read:

- the hook, the closing line, the M line and the check program's flags each match the letters table;
- each shared line reader reads old-format and new-format items alike, and does not read a `**A, the recommendation:**` heading as a `Recommendation:` line;
- A's Why not in the user view is the text of the `#case_against` line;
- an answer of B or S gets the fast read of its `#new_if_b` or `#new_if_s` texts;
- the rulings store reads a refused answer as no ruling;
- each settle kind settles its case and no other;
- every `--help` section a document cites exists, and no document copies a `NO_ANSWER_CASES` row.

## Open decisions

Each becomes one approval-walk item. They are listed in the order he should see them, since the later ones depend on the earlier:

- D1. Which answer letters exist, and what D means on items shown before the change. RT-UND 68 (2026-11-25), RT-UND 70 (2026-11-26), RT-OI 9.2 (2026-11-28), FRL-S9 16 (2026-12-01) and AW26 38 (2026-12-02) each give a different set; PR 6349 reads D as N, and main reads it as "do the alternative".
- D2. How a cost is rated. OD26 5.1 (2026-10-27) rates it weak. MOV2 7 (2026-11-29) rates it weak at most. OI22 24 (2026-11-26) and AW26 20.2 (2026-11-29) rate it none. CRSR 4.2 D (2026-10-28) and AW26 21.2 (2026-11-29) bound it. It includes the reach of OI26 14.2.
- D3. Which items settle without him. The choices are kinds with exceptions (OD26 3.4, 26.4), or five points (BL05 83.4, 2026-11-21, dropped by BL22's re-plan after OI22 1.5, which did not name it), or no filter (BL22 21, 2026-11-25; OI22 1.5, 2026-11-23). It also asks whether guarded Markdown is always shown, and whether every none-rated item settles (G972 17.2).
- D4. Whether he sees the rating of the case against, and what A's section calls it. FRL-S9 16 (2026-12-01) shows "Why not" with no rating; his AW26 37 statement (2026-12-02) asks to keep the case against and its rating.
- D5. Length. No word limit (AR 37, 2026-11-25; OI22 23, 2026-11-26) against about 300 words for the user view (FRL-S9 16); the explain skill caps at 300 (EX 2, 2026-10-28).
- D6. Whether he is told about items settled without him. CRI30 3.1, ML2 7.4 and REF 44 say yes; M3-PD 3 (2026-11-25) says no.
- D7. Whether a clarity rewrite settles without him. REF 19, REF 71 and RT-OI 19 and 24 say yes. His 2026-10-17 ruling says no. REF 3's meaning check is a middle way. It also asks which rule applies when a revision changes what the item does but leaves its case against unchanged: OC-HO 8 (2026-11-22) or BL22 5.5 (2026-11-23).
- D8. One ordering rule. It combines groups (FRL-S9 17), blocking items (M2-1124 17; AW26 22; M1-BLK 2), priority (RT-CI 10.1 against RT-UND 9, RT-OI 9.2, M1-BLK 3 and GHI 6356) and his "do next".
- D9. Either two fast-read rounds per item with read-ahead (FRL-S9 16 with PR 5035), or one round and no read-ahead.
- D10. Item pages. Whether they exist (M2-1028 1, 2026-10-28). Whether they are deleted (CRR-OD 1.1, PA 3, CRSR 8, against AP 6, CRR-AD 1, PIOD27 3.1, RT-OI 9.1). Where they are hosted (AP 2, against FRL-S9 4.3).
- D11. The loose-ends check at walk close: a loose-ends audit skill (PIU 32, 2026-11-26), or no audit (PIOD22 7, 2026-10-24; G783 62.2, 2026-11-19).
- D12. One pull request or a fixed stack. Whether it follows OI22 20 and 21.2's independent rebuild. Whether it moves to G972 18.3.1's store now. Which agent-seat owns the walk tools (SD 16, SD 1, DM 15, or agent-behavior-master, which drew PR 6349).
- D13. Whether to build again the direct recording of a ruling on some of an item's parts (MS2a 17, 2026-11-25). The PR 6203 family built it and closed unmerged on 2026-12-01. AW26's unshown item "Bring back only the direct recording of a ruling on some parts, and refuse to hold an answer to parts" asks it.
- D14. Whether FRL-S9 11 (2026-11-30), which keeps parts, settles his OC-HO 14 words "multiple part answers I don't like".
- D15. Who applies the settle rows. First, whether the program settles by itself every item whose row it can decide from lines it reads (AW26 37 version 5). Then, who judges the rest. The choices are the walk's own agent, a spawned fresh agent (his AW26 37 statement), or a model call on "changes a ruling" (BL05 78.2 Part 5). It is weighed against BL22 21 and the cost of about 14M tokens a month.
- D16. Whether settle kinds are numbered exceptions on the approval page (BL05 17.3, 2026-11-08) or a table kept in the program alone.
- D17. Where file paths, file lists, commands and full citations go when the user does not need them to decide: on agent lines in the walk-document, or in the walk-minutes. user-interaction-master proposed a sentence for the skill, which the user has not seen. Its words: "Write in plain words what the item changes and why; keep file paths, file lists, commands and code names out of the item unless the user must open or run one to decide, and put them in the walk-minutes."
- D18. How an approved ruling is kept from going unbuilt. Either the close step records a build pointer for each approved item, or a daily check lists approved rulings with none (agent-instructions-editor's task #702).

## Walks cited

Short names, as in the rulings inventory's legends:

- AW26: agent-instructions-editor-backlog-decisions-approval-walk-2026-11-26
- BL05: agent-instructions-editor-backlog-decisions-2026-11-05
- BL22: agent-instructions-editor-backlog-decisions-2026-11-22
- OD26: agent-instructions-editor-open-decisions-2026-10-26
- ML2: merge-lane-2-seat-brief-rewrite-without-history-2026-11-02
- REF: walk-me-through-skill-refactor-approval-walk-2026-11-02
- OI22 and OI26: cold-read-improvement-open-items-approval-walk-2026-11-22 and -2026-11-26
- CRI30: cold-read-improvement-open-items-2026-10-30
- HI31: cold-read-improvement-handoff-intake-decisions-2026-10-31
- M2-1028: merge-lane-2-everything-waiting-on-the-user-2026-10-28
- M2-1108: merge-lane-2-pr-2760-pr-2695-and-emergency-stop-merges-approval-walk-2026-11-08
- M2-1124: merge-lane-2-review-lanes-and-merge-batch-auto-start-approval-walk-2026-11-24
- M1-5877: merge-lane-1-pr-5877-wait-for-prerequisite-row-scope-approval-walk-2026-11-30
- M1-BLK: merge-lane-1-walk-items-blocking-a-pull-request-shown-first-approval-walk-2026-11-30
- M3-PD: merge-lane-3-pending-decisions-approval-walk-2026-11-24
- M3-CM: merge-lane-3-claude-md-walk-item-placement-line-approval-walk-2026-11-26
- TS25: timeshift-search-timeout-and-maintenance-agent-seat-names-approval-walk-2026-11-25
- FRL-S9: fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28
- G972: ghi-972-agent-seat-database-service-design-mac-task-lists-fallback-decision-and-cold-read-findings-approval-walk-2026-10-29
- PA: program-alerts-reach-user-as-walk-items-approval-walk-2026-10-27
- EX: explain-skill-reorientation-edits-approval-walk-2026-10-28
- AP: answerable-approval-walk-item-pages-design-open-questions-approval-walk-2026-11-05
- AR: archive-review-ghi-3836-archived-task-list-dispositions-and-mutation-hold-approval-walk-2026-11-20
- RT-CI: reboot-test-carried-items-2026-10-27
- RT-UND: reboot-test-undecided-items-carried-over-from-git-worktrees-redesign-approval-walk-2026-11-22
- RT-OI: reboot-test-open-items-approval-walk-2026-11-26
- OC-HO: overall-cleanup-items-handed-over-from-long-approval-walks-2026-11-21
- OC-RO: overall-cleanup-refreshed-open-items-2026-11-26
- SD: side-discussions-not-followed-up-approval-walk-2026-11-24
- CML: claude-md-lines-already-covered-by-hooks-and-skills-approval-walk-2026-11-21
- CRR-OD: cold-read-research-open-decisions-and-handed-over-items-2026-10-24
- CRR-AD: cold-read-research-artifact-delete-refusal-hook-2026-11-02
- CRSR: cold-read-skill-rebuild-so-programs-do-the-mechanical-steps-2026-10-23-remaining-items
- DM: dispatcher-merge-test-systems-seat-brief-and-session-renames-approval-walk-2026-11-28
- HD: handoff-design-2026-11-01
- NDQ: nodes-design-open-questions-2026-11-23
- NBH27: ned-box-helper-open-items-2026-10-27
- MOV2: nedsnodes-moving-the-project-to-nodes-and-state-machines-2026-11-28-2
- MS2a and MS2b: md-skills-2-agent-seat-items-awaiting-user-ruling-approval-walk-2026-11-21 and -2026-11-26
- PIR: prime-intellect-open-items-refreshed-against-main-approval-walk-2026-11-26
- PIU: prime-intellect-seat-unanswered-items-carried-from-ghi-783-walk-approval-walk-2026-11-22
- PIOD22 and PIOD27: prime-intellect-open-decisions-for-the-user-2026-10-22-2 and -2026-10-27-2
- G783: ghi-783-ghi-md-picks-and-renames-approval-walk-2026-11-05
