# Cold-read guide-book

In a cold read, fresh-agents who did not write a text review it and report where it misled, confused or failed them. This guide-book says why the project does cold reads, what principles guide them, what they are good and bad at, how to use them, and which of the cold-read nn-system's programs stay running. For how to do one, read `.claude/skills/cold-read/SKILL.md`; for the programs, `nn-systems/cold-read/cold-read.system.design.md`; for what reviewers are asked, `.claude/skills/cold-read/prompts/` and, for Question 4, What should be code, its prompt in `nn-systems/cold-read/cold-read-fast-read.py`.

## Why we do cold reads

A cold read takes a text that is hard to read and helps replace it with one that an agent or person with minimal context reads accurately: the reader's understanding matches the writer's.

A writer cannot test this alone. An agent writes by default as if its reader shared its context, and it cannot judge what a reader without that context will make of its words. So when a reviewer's reading differs from what the writer meant, favor the reviewer's reading and change the words.

The project's design depends on this. A code-prompt-code program hands many small steps to fresh-agents, which start with only their prompt and what the glossary's entry fresh-agent lists. Those steps work only when each fresh-agent interprets its prompt correctly, and cold reads are how the project makes prompts that fresh-agents interpret correctly.

Cold reads also protect the user's attention. The user does not hold the whole project in his head, and he cannot answer a question when he lacks the context for it. A text that a reader with very little context, and no more than he reads, understands is a text he can understand too.

## Principles

**Assume less context, never more.** A text may assume its reader has somewhat less context than the reader really has. Assuming more is a mistake, because it confuses the reader.

**The fresh-agent is the test reader.** A prompt handed to another agent should work for a fresh-agent, even when the agent receiving it knows more, because explanations written for a fresh-agent tend to be cleaner and simpler. The context of an agent already deep in a task is too particular to its situation to test against: a prompt that works there has shown only that it works there.

**A reviewer reads what the reader would read.** A document should be understandable from itself and what it links to. A reviewer follows those references as far as it needs to, because a real reader would.

**The limit on a reviewer's context should suit the text's reader.** Who a text is written for is its text-intended-reader-category. The user, unlike agents, does not hold the whole project in his head, so a reviewer standing in for him should not either. A cold-read-fast-read tells its reviewer to read only what a reader of the category given by `--text-intended-reader-category` would read; the reviewers of a cold-read-full-run are not yet limited this way.

**Any confusion counts, from a reviewer like the text's reader**, such as a model of the reader's kind given only what the reader would have. A misreading by a reviewer unlike that reader may not matter. The list of problems is the union of what the reviewers report, not the intersection. If one reader in ten is confused, that is a lot of confusion, and busy, distracted agents do worse than a reviewer does.

**Fix by clarifying, and be careful about adding.** Every word subtracts attention and adds complexity. Before fixing a passage, ask whether the passage is needed at all. Act on a finding that something is missing only when the missing information is important, and known to you but not to other agents. When it is important and you do not know it either, ask the user, as step 4 of the /cold-read skill says, or, in a design, defer it where step 7 allows.

**A correct restatement does not show that an idea is sound.** A reviewer can accurately restate an idea that is itself confused, so a text that reads clearly can still be wrong.

## What cold reads are good and bad at

A cold read is good at finding where a reader without the writer's context misreads a text, is confused by it, or meets a word that the text or the glossaries use another way. Its prompts also hunt defects, such as a case the document's mechanism will meet that the document neither settles nor defers.

A cold read is bad at two things:
- **Whether the idea is sound.** For what a design or plan does, as distinct from how it reads, use /sanity-check.
- **Agreement between texts reviewed apart.** A reviewer reads the text it is given and what that text links to, so it cannot see that two separate texts contradict each other or ask the same thing, such as two items of one approval-walk each read on its own. No cold-read program reads such texts together.

## How to use cold reads

A cold-read-fast-read is cheaper and quicker than a cold-read-full-run, so use it freely. A cold-read-full-run runs seven reviewers, and an eighth that asks Question 4, What should be code, and often takes twenty minutes or more, so run one only where step 2 of the /cold-read skill calls for it or the user asks for one.

The reviewer must not share the writer's conversation. A subagent forked from the writer reads as the writer does, so it cannot show how a reader without that conversation reads the text. Where the /cold-read skill calls for a cold read, run its programs, which start fresh reviewers; a reviewer you start yourself for any other reason must start fresh too, not as a fork.

Words the user has approved before are not exempt: when a reviewer misreads them, that is still a sign they need clarifying. Whether the clarification goes back to him is settled by step 9 of the /cold-read skill during a cold read, and by `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md` otherwise.

## Programs that stay running

None of the cold-read nn-system's programs is built to stay running: each runs one job, such as a cold read, and exits. Its two scheduled jobs are the entries of `nn-systems/general-tools/scheduled-jobs-on-each-machine.json` whose `program` is under `nn-systems/cold-read/`.
