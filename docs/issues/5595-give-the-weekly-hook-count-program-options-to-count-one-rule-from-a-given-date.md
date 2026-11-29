---
issue: "[Give the weekly hook-count program options to count one rule from a given date](https://github.com/nedsnodes/nedsnodes/issues/5595)"
---

# Give the weekly hook-count program options to count one rule from a given date

## What the program does, and what it cannot answer

Each hook starts its message to an agent with its rule's ID, as in `[rule checkout-freshness-branch-behind-main-update]`. `nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py` runs on ned-box every Monday. It reads the copies the log-store keeps of both machines' transcripts, counts each firing of a registered hook's rule once, and writes one report, which lists the rules not seen and gives every rule's count. The section "A thirty-fifth job: a weekly report of hook rules not seen since their rule IDs were added" of `docs/issues/1058-daily-maintenance-in-one-daily-step-starting-with.md`, the GHI-MD of GHI [Regular maintenance: the list of maintenance jobs, how often each runs, and how each reaches the user](https://github.com/nedsnodes/nedsnodes/issues/1058), describes it.

It counts each rule from the commit that added the rule's ID, and prints no count, only the path of the report it wrote. So it cannot answer "how often did this rule fire in the last 30 days?"

## Why

`CLAUDE.md` tells an agent to search the last 30 days for a problem's traces before it proposes a check; the user approved that on 2026-11-25, and pull request [CLAUDE.md guard rule: search the last 30 days for a problem's traces before proposing a check for it](https://github.com/nedsnodes/nedsnodes/pull/4649) carries it. He asked on 2026-11-24: "If we're going to do a ton of checking, how can we make checking efficient or more efficient? Maybe there is no other way." He said a tool is worth building only if it makes the search 30% to 50% faster or more.

A subagent measured one such search on 2026-11-24. `rg` over 30 days of ned-box transcripts, 18 GB in 30,678 files, took 1 to 3 seconds, but the whole search took 370 seconds and about 106,000 tokens, mostly spent working out where to look and on slow commands. A raw count of a rule's ID counted each firing about 7 times, because the transcripts hold each firing more than once.

## The proposal

Add two options to the program, `--rule <rule ID>` and `--since <YYYY-MM-DD>`. Given both, it prints that one rule's count from that date to now and writes no report. For example, on ned-box:

`python3 nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py --rule checkout-freshness-branch-behind-main-update --since 2026-10-30`

A question about how often a hook fired then takes one command instead of 6 or 7 tool calls, with the right count. On 2026-11-29 one run of the program as it is, counting every rule over all of its history on ned-box, took 44.5 seconds, against 370 seconds for the 2026-11-24 search: at least 85% less time. That compares running a known command with a search that also had to work out where to look.

The options help only questions about how often a hook fired. A search for a failure described in words gains nothing. A firing from before the commit that added the rule's ID is still not counted.

The alternative is to build nothing, and tell agents to read the weekly report at `nedlern@ned-box:/home/nedlern/nedsnodes-logs/maintenance-job-reports`, whose counts start at the commit that added each rule's ID, not 30 days ago.

## Not yet decided

None of these was in the item the user was shown:

- What the program does when only one option is given, and whether `--since` defaults to 30 days ago.
- What it does with a rule ID no registered hook writes, or a date it cannot read.
- Whether `--since` is a UTC date, and whether that day is counted.
- Whether it prints the date it really counted from when that is later than `--since`, because the rule's ID is newer, so that a partial count is not taken for a full one.
- What it prints, and its exit status, when a transcript cannot be read.
- How its output line is written, and whether the program's own `--transcript-directory` and `--report-directory` options work beside the two new ones.
- How an agent finds the rule ID, which a message shows after `[rule `, and where in the repository it runs the command.

## The companion change to `CLAUDE.md`

The options help only an agent that knows of the command. The proposal is to add this sentence to `CLAUDE.md`, right after its sentence that says to "search every place the problem would leave a trace over the last 30 days":

> To count how often a hook rule fired, run `python3 nn-systems/general-tools/claude-code-registered-hook-rule-ids-in-both-machines-transcripts-weekly-count-and-never-seen-rules-report.py --rule <rule ID> --since <YYYY-MM-DD>` on ned-box.

Its alternative is to name the command in the /find-info skill instead. The sentence waits for the options to be built, and before the user is asked to approve it, it needs a cold-read-fast-read of its own, and a call to the advisor, the stronger reviewer model an agent can consult.

## Where it stands

The options were item 26 of 30 of approval-walk cold-read-research-refreshed-open-items-2026-11-26, which the agent-seat cold-read-research holds on the Mac, in `/Users/el/agents/cold-read-research/docs/walk/cold-read-research-refreshed-open-items-2026-11-26.md` and its walk-minutes beside it; both go to `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/` when the approval-walk closes. The user answered on 2026-11-29: "lets defer item 26 and save it as a GHI." He has approved neither the options nor the `CLAUDE.md` sentence.

## Next action

When the user wants to take this up, ask him in an approval-walk to approve or disapprove adding the two options. Build nothing before he approves.
