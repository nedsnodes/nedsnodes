---
name: arbitrate
description: Use when your work waits on a point that agents disagree on, no program or seat-brief says how to settle it, and either three rounds have left it unsettled or every agent's answer is already final. Runs the program that gives the disagreement to an agent-arbitrator, a fresh-agent on a different model, and does what the program prints. Not for design-to-main's arbitrator, a conflict with main, a pull request author's decline of a blocking finding, or a proposed change to a GHI-MD or an nn-architecture-overview, which each have a rule of their own.
---

# arbitrate

## When to load it

A strike is one round that leaves a point unsettled. Load this skill after the third strike on a point. Load it at once when the agents' answers are final, so that asking them again would add nothing: for example, two agents that graded the same cold-read findings, each in one finished report, proposed different fixes.

Leave a disagreement that a program or a seat-brief already settles to that program or seat-brief.

## What to do

1. On ned-box, outside the repository, write a package file, a JSON file in the form `nn-systems/skills/arbitrate/arbitrate-agent-conflict-points-and-both-sides-answers-package-schema.json` gives. Put in it every open disagreement of one piece of work, such as one document or one pull request, as one point each. Name the files from both sides, as ned-box has them. Give the conflict an id that names the piece of work, such as `pull-request-5532`, and give every point an id. Use the same conflict id and point ids whenever you arbitrate this conflict again, because the program counts its tries by them.

2. From the top of your checkout on ned-box, as a background task, because a run can take up to 2 hours, run `python3 nn-systems/skills/arbitrate/arbitrate-agent-conflict-try-start-and-user-ruling-record.py arbitrate --conflict <conflict id> --package <package file>`. From the Mac, run it through `ssh nedlern@ned-box`, in a checkout there.

3. Do what the `next` field of the JSON object it prints says.
