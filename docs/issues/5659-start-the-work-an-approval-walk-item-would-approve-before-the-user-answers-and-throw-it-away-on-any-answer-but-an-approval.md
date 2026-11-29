---
issue: "[Start the work an approval-walk item would approve before the user answers, and throw it away on any answer but an approval](https://github.com/nedsnodes/nedsnodes/issues/5659)"
---

# Start the work an approval-walk item would approve before the user answers, and throw it away on any answer but an approval

In an approval-walk the agent shows the user one item at a time. When he approves one by answering A, the agent starts the work that item approves, such as a code change. This GHI proposes speculative execution: starting that work while he is still reading the item, so that when he approves it, some or all of the work is already done. Nothing here is a decided design, and nothing is to be built from this text alone. Owner: the agent-seat fleet-restart-at-login.

## The user's priority instruction

The user called this GHI important. On 2026-11-29 at 06:53Z he answered the item that proposed filing it with "A mark these this important". That is his instruction on the work's priority. The `high-priority` label is not on the issue, because that label is for pull requests.

That answer approved item 2.5, "Where the fix belongs", of fleet-restart-at-login's approval-walk `fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28`. The item's recommendation was "hand your words to cold-read-improvement as a new requirement for GHI 2464, and file a GHI on speculative execution." So what he decided is that this GHI be filed and that it is important. He was shown the proposal below in item 2.3, "Your idea: work ahead as if you will answer A", and has not ruled on its details.

The walk-document and walk-minutes are on ned-box, under `/home/nedlern/agents/fleet-restart-at-login/docs/walk/`, as the approval-walk's name with `.md` and with `-minutes.md`, until the approval-walk closes; then they are in the log-store, under `/home/nedlern/nedsnodes-logs/walk/`.

## The user's words

On 2026-11-28 at 20:56Z, as item 2.3 and the walk-minutes hold them:

"I guess, I don't know if these other GHIs cover it, but I'm interested in what I would call speculative calculation, or if there's a word for it in computer science, speculative execution, that I can assume I'm going to say an A and then do some stuff, do all sorts of stuff, assuming I'm going to say an A. And then if I don't say an A, I'll have to undo that stuff and do whatever else. But I think I say A like 80% of the time, so that speculative execution might be pretty cool, and then things would really zip along. Anyway, back to you. I'll wait to see what you and your advisor, if you bring one in, thinks."

On 2026-11-29 at 04:27Z, answering item 2.3:

"We can file a GHI on truly speculative execution, but if I type A I should see the stuff very fast. We are changing D so that there is a do something and do not do someting choice, so D should be easy in most cases, as it just does nothing. I supposed in the cases that the anser to item N affects item N+1 the pre-written N+1 will need to be re-wrttien, but that will be rare, and if so it just won't be instant."

A and D in his words are the answers approve and disapprove. The second passage asks for two things: a GHI on speculative execution, which is this one, and a fast next item after an A, which is GHI 2464's.

## What is proposed

Item 2.3 put the user's idea in three parts, which it called tiers 1, 2 and 3. This GHI is only tier 3, starting the approved work itself:

- The work an A approves, such as a code change, may start before the user answers, but only where it stays local and can be thrown away, such as uncommitted changes in a git worktree of its own. The changes stay uncommitted because the turn-end push hook, `nn-systems/general-tools/agent-seat-owned-nn-topic-branches-push-and-draft-pr-open-stop-hook.py`, pushes the commits on the agent-seat's branches at the end of a turn and opens a draft pull request for a branch that has none.
- Nothing leaves the agent-seat before the user's answer is recorded in the walk-minutes: no message to another agent-seat, no write to a GHI, no push and no pull request.
- On any answer but an approval, or if the item changes before he answers, the work is thrown away.
- An approval commits the work, as a git commit of the uncommitted changes.

The user estimates that he answers A about 80% of the time. That is his estimate, not a count. The walk-minutes record every answer, so the real rate can be counted.

## Not in this GHI

Tiers 1 and 2, and the fast next item as a whole, belong to [GHI 2464, Make approval-walks wrap up faster: read the next item ahead, reread after a fix only when the fix touches facts, and stop the /Volumes false alarm in cold reads](https://github.com/nedsnodes/nedsnodes/issues/2464), owned by the agent-seat cold-read-improvement. Tier 1 prepares the next item before the user answers. Tier 2 gives the new texts that an A would add their cold-read-fast-read while he reads the item. Neither does any of the work an item approves.

## Related GHIs

- [GHI 3896, Move approval-walk bookkeeping from the walk-me-through skill into the walk check program](https://github.com/nedsnodes/nedsnodes/issues/3896): its proposal 8 has the walk check program, `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, say that approved work must wait when its files overlap work still running. It also holds that the walk check program gains no chain of steps, each refusing until the one before it is recorded, until approval-walks move onto the runner of [GHI 5227, Move the whole project to nodes and state machines](https://github.com/nedsnodes/nedsnodes/issues/5227).
- [GHI 216, Three mechanical checks agents keep forgetting to run: file-overlap before work starts, exit status through a pipe, and the settled-decision list](https://github.com/nedsnodes/nedsnodes/issues/216): its part 1 proposes a file-overlap check for all work.
- [GHI 1268, Catch a guarded file changed without the user's approval, ask him, and keep every version](https://github.com/nedsnodes/nedsnodes/issues/1268): its hook notices an edit to a guarded-file made before the user approved it and tells the agent to ask him.
- [GHI 1515, One Claude Code hook starts slow work early and a later hook adds the result, and a wiki page on hook techniques for controlling and instructing agents](https://github.com/nedsnodes/nedsnodes/issues/1515): the same technique of starting early and using the result later, for hooks.
- [GHI 1809, Approve obvious approval-walk items automatically, by criteria drawn from the user's tracked obvious approvals, after the advisor checks each one](https://github.com/nedsnodes/nedsnodes/issues/1809): another way to shorten the wait, by not asking about obvious items.

ghi-guide-agent, asked on 2026-11-29 with `--include-closed` whether any GHI covers this subject, found none, open or closed.

## Open questions

None of these is decided.

- How often does the user answer A, counted from the walk-minutes? Is the rate different for the kinds of item whose approved work could start early?
- How much time would this save? Work an item approves goes to a background subagent or to Codex while the approval-walk stays open, so the saving is in when the work finishes, not in how soon the next item shows.
- Which approved work qualifies? Work that is itself a message, a GHI write or a push cannot start early, though drafting its text locally might.
- What else counts as leaving the agent-seat, such as a write to the log-store, a cold-read-record shipped there, or a published page?
- What becomes of the work when the approval-walk closes without an answer to the item, or when the agent-session ends before he answers?
- What happens when he approves while the work is still running, or after it failed?
- What happens when an item's work edits a guarded-file? The instruction-file guard refuses such an edit without the user's approval words, and GHI 1268's hook would report it.
- What happens when the early work edits files that other work is still changing, or that the work of a later or earlier item in the same approval-walk also changes?
- How is it noticed that the item changed before he answered? One possibility is the one GHI 2464's change 1 gives for its read ahead: a program keeps a hash of the item's text from when the work started, and compares it when the answer is recorded.
- Which answers count as an approval here? The user can approve with added words, or approve after an advisor check, and either can change what is approved.
- Does the early work run the checks approved work runs, such as its tests and the cold-read-fast-read of the texts it adds, before or after the answer?
- What starts the early work, and what throws it away or commits it: the walk check program, the agent, or another program?
- How are the limits kept, rather than remembered? For example, the push hook handles only worktrees with a branch checked out, so a worktree on a detached HEAD would not be pushed even if the early work made a commit.
- Which parts run as a program and which need judgment? Deciding whether an item's work is safe to start early seems to need judgment; finding files that two pieces of work both change, and throwing work away on a recorded answer, do not. Does the program part wait for the runner of GHI 5227?
- How many tokens would thrown-away work cost, and what limit, if any, does the user want on it?
- The approval page, `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md`, section "How to ask, and how to make a change", says to "put the change to him and leave it unmade until he answers". How does starting an item's work before he answers fit that rule?

## Next action

fleet-restart-at-login counts, with a script, the share of A answers from the answer lines of the walk-minutes in the log-store, such as "the user answered approved", and writes a design into this GHI-MD that answers the open questions or names those the user must answer. It then brings the design to the user in an approval-walk. Building waits for his approval of that design.
