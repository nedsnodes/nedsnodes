---
issue: "[The start-agent-seat skill's founding steps: their defects, and which of them a program should do](https://github.com/nedsnodes/nedsnodes/issues/4009)"
---

# The start-agent-seat skill's founding steps: their defects, and which of them a program should do

## What is wrong

`.claude/skills/start-agent-seat/SKILL.md` tells an agent how to found a new agent-seat on ned-box: choose its name (step 1), have the user approve its seat-brief (step 2), write the first-prompt file and the approval file, `/home/nedlern/<name>-approval.txt`, which holds the user's approval words (step 3), run `scripts/launch-claude-ubuntu` (step 4), and check that the new agent-seat started (step 5). Cold-read-full-runs of the skill found the defects below. Each run reviewed an edit to other sentences of the skill, so every defect below is in text that edit did not change, and was recorded in this GHI-MD instead of being fixed in that edit. The reports and the triage are in these cold-read-records:

- `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-start-agent-seat-2026-11-20-3`, a cold-read-full-run of an edit to step 2's last sentences, and `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-start-agent-seat-2026-11-20-2`, its first cold-read-fast-read.
- `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-start-agent-seat-2026-11-28-2`, a cold-read-full-run of the two sentences that pull request [#5534](https://github.com/nedsnodes/nedsnodes/pull/5534) adds to step 2, and `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/SKILL-start-agent-seat-2026-11-28`, its first cold-read-fast-read.

The description and the opening paragraph:

- The trigger "a new named Claude agent, agent-seat or seat" can match a request for a subagent or for an agent-seat run by another agent-binary, though the steps make only a Claude Code agent-seat. The parenthesis "(the Ubuntu machine)" restates the glossary's definition of ned-box in other words.
- "Runs from an agent-session on either machine" does not say that step 1 needs the ListAgents tool, which Claude Code gives its agent-sessions and other agent-binaries do not, nor what to do when the tool is missing.
- "The launcher" is used in the opening paragraph and in step 1 before step 4 shows that it means `scripts/launch-claude-ubuntu`; the repository also has `scripts/launch-claude-mac`.

Step 1, the name:

- The uniqueness check misses a stopped agent-seat on the Mac when the check runs on ned-box. Step 1 has an agent on ned-box rely on the ListAgents tool for the Mac. ListAgents lists only agent-sessions that are running now, and lists the other machine only when Remote Control is connected. A Mac agent-seat whose agent-session is not running is not in the list, so its name passes the check.
- The check does not look at tmux sessions on ned-box. When a tmux session of that name already exists, step 4's launch prints "a tmux session named <name> already exists" and starts nothing.
- The check does not look for a transcript or a session-handoff left under the name. When the agent-seat has a transcript worth resuming, the handoff-supervisor resumes it and prints that it is ignoring the first prompt; a waiting session-handoff likewise starts the agent-session from that handoff (unverified for the session-handoff).
- Step 1 says nothing of a name that starts with `-`, which the launcher refuses, of a letter outside ASCII, which the launcher's character test also refuses though "letters" covers it, or of a name too long to be a file name or a tmux socket name.
- Step 1 gives no outcome for a listing that fails, such as an `ssh` error, or for a name it finds in use.
- The Remote Control name is the agent-seat's name only until the user renames the agent-seat in claude.ai; the handoff-supervisor then uses the stored name. "The name also names the agent-seat's Remote Control address" does not cover that case.

Step 3, the two files:

- The first-prompt file tells the new agent-session to "Save the text below, unchanged, as `CLAUDE.local.md`". The handoff-supervisor strips the file's leading and trailing whitespace and adds a line after its text: "The text above this line came from the handoff-supervisor's --first-prompt-file or --first-prompt; the user did not type it." (`FIRST_PROMPT_FROM_LAUNCH_COMMAND_NOT_TYPED_BY_THE_USER_LINE` in `nn-systems/handoff/handoff-supervisor.py`). Nothing marks where the approved text ends, so an agent that obeys the instruction word for word saves that line into its seat-brief.
- The first prompt does not say to write `.walk-approved` and `CLAUDE.local.md` with the Write tool. The instruction-file guard sees only Edit, Write and NotebookEdit calls. A seat-brief written with a shell command leaves the marker unspent, and the unspent marker then approves the agent-seat's next guarded write. The instruction also says to save the file first, and only after that what must come before the save.
- `/home/nedlern/<name>-approval.txt` holds the user's words alone. The instruction-file guard's refusal says another agent's message is the user's approval only when it quotes his words with the agent-session and the time he wrote them, so a new agent-session that reads that refusal may judge the file is no approval. The file's name says neither whose approval it holds nor what it approves.
- On the Mac, "write them locally" names no directory. A file named `<name>-first-prompt.md` inside a checkout is a reusable-prompt to the instruction-file guard, which refuses the Write. The skill gives no `scp` command, and the local copies are never removed.
- No step covers a write or copy that fails partway, and a second attempt under the same name can pair a new first-prompt file with an old approval file.

Step 4, the launch:

- When `git worktree add` fails, the launcher prints "could not make … a checkout; see the git error above" and exits 1 without starting the agent-seat (`scripts/launch-claude-ubuntu`, the `else` branch after `git worktree add`). The skill's words, "the worktree could not be created", are not the launcher's. After this failure `~/agents/<name>` exists, so a second try fails step 1's check, and the two step 3 files stay in `/home/nedlern/`.
- The skill does not cover the launcher's other outcomes: "a tmux session named <name> already exists", after which no new agent-seat starts and the launcher exits 0; "preparing or starting <name> on the box failed", which also covers the handoff-supervisor's refusal, with exit 5, when the agent-seat's GitHub token file cannot be read; the refusal when `NEDSNODES_SEAT_GITHUB_ACCOUNT` is set; and "could not write agent-home-marker", after which the agent-seat starts without the marker. A failed or slow `claude update` lets the launch go on, and an agent-home that is already a checkout is used as it is, yet the skill states the update and the agent-home's state as done.
- "running the launcher again brings the agent-seat back" does not say which command. The step-4 command passes `--first-prompt-file`, and step 5 moves that file into the log-store, after which the handoff-supervisor refuses the missing file inside the detached pane and the tmux session closes, while the launcher has already exited 0.
- On the Mac, the launcher uses `NEDSNODES_AGENT_BOX` whenever the caller's shell sets it, so the step-4 command can reach an SSH destination other than ned-box.

Step 5, the check:

- When the handoff-supervisor has exited, the tmux session is gone, so `tmux -L <name> capture-pane -p` has nothing to show. The skill names no other place to look, though the handoff-supervisor copies its pane's output into the agent-seat terminal captures directory, which `nn-systems/handoff/agent_seat_terminal_captures__common.py` names. The copy starts once the handoff-supervisor holds its supervisor lock, early in its startup, so an exit before that leaves nothing there.
- In the wait command, the `;` before `cat` leaves `cat` outside the `&&`, so when `tmux -L <name> ls` fails the loop is skipped and `cat` still runs. The tmux test runs once, before the loop, so an agent-seat that exits a moment after launch still costs the full five-minute wait. The `ssh` command has no timeout of its own, and an agent-binary whose shell tool stops commands sooner than five minutes gets neither outcome the step names.
- "a minute or more after the launcher returns" is not a lower bound anything enforces, so a file that appears sooner is not a sign of a fault.
- The skill does not say what to do when the printed `CLAUDE.local.md` differs from the approved text, nor whether "the same" means the same bytes or the same words. The next sentence moves the files and reports success whenever the file appears.
- After "show the user the last lines" the skill gives no next step: it does not say what becomes of the two step 3 files, or of an agent-seat running without its `CLAUDE.local.md`.
- Nothing creates `/home/nedlern/nedsnodes-logs/seats/<name>/` before the two files are moved into it (unverified for every new name). From the Mac the move must run on ned-box over `ssh`, which the step leaves unsaid, and a second attempt can find files of the same names already there.
- "tell the user the agent-seat is running" rests on a tmux test made before the five-minute wait.
- The user is told to type the bare `launch-claude-ubuntu <name>` on his Mac, but the launchers are not on the Mac's PATH, as the docstring of `nn-systems/general-tools/mac_reference_checkout_launcher_scripts_directory_path_constant__common.py` says, so the command fails there. When the agent-seat has already exited, the launcher starts a new tmux session instead of attaching, without the first-prompt file.
- Five minutes of waiting is called "never appears", and the skill does not say what to do when the file appears later.

Seat-brief content, in step 2's first sentence, which neither edit changed:

- "its first job" stays in the seat-brief after the job is done, so a later agent-session of the same agent-seat may read it as current work. The sentence also assumes the user named a first job; a user who asks for an agent-seat that waits for work has named none, and the first prompt's "Then do the first job the text names" then points at nothing.
- "without dates or attributions" can mean either no citation of when and where the user said his words, or no mention that he said them at all. Read literally, it also drops a date that is part of the job, such as a deadline.
- Nothing ties the text the user approved to the file step 3 uses, and the agent copies his approval words by hand.

Words the skill uses where the glossary has its own term, or where one word has two meanings:

- "with no shell left in it" is the glossary's leftover-shell, and "seat" in the description is its agent-seat.
- Step 4 defines the agent-home again in its own words, and step 3 calls the same directory "your working directory, which is the root of your checkout".
- "the agent-seat's session" in step 5 means its tmux session, and can be read as its agent-session.
- "address" means the Remote Control name in step 1 and the SSH destination in step 4 ("the box's address", "the launcher's default address `ned`"), where "the box" is ned-box.
- Step 3 has "the agent-seat" write its `CLAUDE.local.md`, and step 5 has "The agent-session" write it. Both mean the new agent-seat's first agent-session, and the skill's own reader is an agent-session too.
- "multi-part" is hyphenated as if it were a project-term, and neither a glossary nor `docs/nedsnodes-wiki/nedsnodes-ordinary-hyphenated-words-list.md` has it.
- The heading "First prompt" names what the glossary calls initial-agent-instructions.

## Why it matters

Some of these can leave a new agent-seat running from a seat-brief the user did not approve, or not running while the user is told it is. The skill is followed rarely, so an agent meets each case without practice.

## Which steps a program should do

`CLAUDE.md` says a step that needs no judgment goes in code. Question 4 of each cold-read-full-run, in `question-4-what-should-be-code-answer.md` of the cold-read-records above, named these steps of the skill as such steps:

1. Writing the approved seat-brief into `~/agents/<name>/CLAUDE.local.md` could be done by the launcher, for example with an option such as `--seat-brief-file`, before the tmux session starts. That would remove the first-prompt relay, the `.walk-approved` copy, the step-5 wait and the comparison.
2. The launcher could exit nonzero, without starting the agent-seat, when it cannot write `agent-home-marker`, and when the `--first-prompt-file` it was given does not exist on ned-box. When it is given `--first-prompt-file` and a tmux session of that name already exists, it could exit nonzero with a code of its own instead of 0.
3. A name-check program could test the name's characters and length, and, on ned-box over `ssh` when it runs on the Mac, `~/agents/<name>`, the tmux sockets, a waiting session-handoff and a transcript worth resuming under the name, and print for each machine whether the name is free, in use, or could not be checked. Checking `~/agents/` on the Mac from ned-box would need the existing ned-box-to-Mac request channel, `scripts/mac-request-from-ned-box-forced-command.py`, to answer a new kind of request.
4. One program could detect which machine it runs on and act for it: run the right Typora opener, write the two files and copy them to ned-box when it runs on the Mac, and set `NEDSNODES_AGENT_BOX` when it runs on ned-box. Instead of that last part, the launcher could choose its default SSH destination from the machine it runs on, which removes step 4's second command.
5. If change 1 is not built, the step-5 program could compare the files with `cmp`, move the two files into the log-store on success, and on a timeout print what it found and exit nonzero. Change 1 removes change 5's comparison and move and the file-writing half of change 4, but not the check that the agent-seat is running: a start-check program could test the tmux session on ned-box with its own `ssh` timeout and a total time limit, print one of RUNNING or EXITED, print on EXITED the last lines of the agent-seat's terminal capture, and print the full Mac attach command, built from the constant in `nn-systems/general-tools/mac_reference_checkout_launcher_scripts_directory_path_constant__common.py`, only after RUNNING.
6. When the user approves the seat-brief, a program could record a hash of the file he was shown, write the approval file from his message in the agent-session's transcript, which `scripts/search-user-messages-in-transcripts.py` already searches, and refuse to write step 3's files when the seat-brief has changed since he approved it. With change 1 the hash check applies to the file the launcher is given, and the approval words still go to the log-store as the record of his approval.

Question 4 of this file's cold-read-fast-read of 2026-11-29, in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/cold-read-records/4009-the-start-agent-seat-skill-founding-steps-their-defects-and-which-of-them-a-program-should-do-2026-11-29`, suggests additions to these changes and steps they leave to an agent. They are not decided.

GHI [#2608](https://github.com/nedsnodes/nedsnodes/issues/2608), which moves sixteen steps of merge-lane-2's seat-brief into programs, is the same kind of work for another document.

## Next action

Ask the user which of the six program changes above to build; change 1 is the one that removes the most steps and defects. Verify each claim marked (unverified) before fixing it. Then rewrite the skill so that it calls those programs, and fix in the same pull request each defect above that the programs do not remove. Changes to the skill need the user's approval, so the rewrite goes to him in an approval-walk.
