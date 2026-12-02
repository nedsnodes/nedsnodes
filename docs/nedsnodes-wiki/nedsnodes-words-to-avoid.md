# Words to Avoid

This page lists words to avoid in this project and what to write instead. We avoid words which have multiple meanings or no clear meaning. Instead we use words that have a clear meaning in this project. A listed word can be used when it is used in its most common English meaning, or sits inside code or a quotation, or is talked about rather than used. Write a word you talk about in backquotes, as the table's first column does.

`scripts/style-guide-word-checker-hack.py` reads the table below. After an agent's Edit or Write of a markdown file, `scripts/style-guide-word-checker-markdown-edit-hook-hack.py` reports each listed word in the text just written, and the writer decides whether each hit needs changing. Changing a row changes what the hook reports. A form is also reported with a capital first letter, such as "Seat" at the start of a sentence; besides the forms in the third column, the checker skips code, link targets, paths and text in double quotes.

## Words to avoid

| Word | Forms flagged | Forms not flagged | Write instead |  |
|---|---|---|---|---|
| `land` | `land`, `lands`, `landed`, `landing` | | "merge", "merges", "merged" or "merging", matching the form written |  |
| `home` | `home`, `homes` | `agent-home`, `/home/`, `home directory` | agent-home for the directory an agent-seat works in; canonical location for the one authoritative place a document or fact is kept |  |
| `draft` | `draft`, `drafts` | `__draft`, `docs/drafts/`, `draft pull request` | `__draft` for the filename suffix; "pending approval" for text that waits for the user's approval; `queue-drain-candidate` for the GitHub label; `docs/drafts/` for the directory |  |
| `walk` | `walk`, `walks`, `walked`, `walking` | `approval-walk`, `approved-by-walk`, `walk-document`, `walk-minutes`, `/walk-me-through`, `docs/walk/` | approval-walk for the event; walk-document for the file `docs/walk/<name>.md`; approved-by-walk for what the user approved in an approval-walk; "put to the user in an approval-walk" for the act |  |
| `seat` | `seat`, `seats`, `seated` | `agent-seat`, `seat-branch`, `seat-brief`, `reincarnate-seat`, `retire-seat` | agent-seat for the identity; agent-session for one running conversation; "the agent-seat's name" for the name of an agent-seat; working directory for where an agent-session works when that is not its agent-seat's agent-home; cold-read-cell for one reviewer in a cold-read-full-run |  |
| `head` | `head`, `heads` | `head commit`, `frozen-head`, `HEAD`, `head branch` | nn-head-commit for the commit at the tip of a pull request's branch; frozen-head when the point is that the pushed nn-head-commit must not be amended; `HEAD`, in capitals, for what a Git checkout has checked out |  |
| `drain` | `drain`, `drains`, `drained`, `draining` | `queue-drain` | queue-drain for the procedure that empties the four queue directories and `docs/drafts/`; "is promoted to" for an item that leaves a queue for its approved location |  |
| `issue` | `issue`, `issues` | `GitHub issue`, `issue-marker`, `/issues/`, `gh issue`, `ghi` | GHI for a GitHub issue; "problem", "defect" or "concern" for something wrong |  |
| `load-bearing` | `load-bearing` | | what the thing does, such as "changes what the tool does"; otherwise "required" or "essential" |  |
| `first-hand` | `first-hand`, `firsthand` | | "directly", "seen in <source>", "from the transcript" |  |
| `stand-in` | `stand-in`, `stand-ins` | | fake for a working substitute that tests run against; test fixture for throwaway data or a repository that tests use; test double when the kind does not matter; "temporary replacement" otherwise |  |
| `doctrine` | `doctrine` | | "rules", "decisions" or "conventions", naming the document that holds them |  |
| `box` | `box` | `ned-box` | ned-box |  |
| `brief` | `brief`, `seat brief` | `seat-brief` | seat-brief for an agent-seat's standing file; "the subagent's prompt" for instructions given to a subagent |  |
| `fast read` | `fast read`, `fast-read` | `cold-read-fast-read` | cold-read-fast-read |  |
| `cold-read run` | `cold-read run` | | cold-read-full-run for the review by every cold-read-cell; cold-read-cell for one reviewer |  |
| `first prompt` | `first prompt` | `initial-agent-instructions` | initial-agent-instructions |  |
| `runtime` | `runtime` | | agent-binary for `claude`, `codex` or `agy`; "run time" for a duration |  |
| `ruling` | `ruling`, `rulings`, `ruled`, `unruled` | `user-ruling` | user-ruling for a recorded decision of the user; "the user decided" for the act; "the user has not decided" for unruled; "the reviewer decided" for a decision that was not the user's |  |
| `harness` | `harness` | `test harness`, `evaluation harness` | "Claude Code" or "Codex", naming the program an agent runs inside, or agent-binary when either is meant; "test harness" for test scaffolding |  |
| `shape` | `shape`, `shapes` | | "design", "structure", "format", "option", "case" or "pattern", whichever is meant |  |
| `live` | `live` | | "running", "current", "merged", or "real", as in "tested against real processes" |  |
| `fleet` | `fleet` | | "the agent-seats" for the agents; "both machines" or "the project" for the whole installation; "the old system" for the system before nedsnodes |  |
| `cell` | `cell`, `cells` | `cold-read-cell`, `sanity-check-cell`, `cold-read-cells`, `sanity-check-cells` | cold-read-cell or sanity-check-cell; "pull request reviewer" for one reviewer of a pull request |  |
| `gate` | `gate`, `gates` | `main-gatekeeper`, `submit-to-PR-gate` | main-gatekeeper for the program; submit-to-PR-gate for the design-to-main state; "branch protection" for GitHub's rule on main; "merge checks" for the checks a pull request must pass before merging |  |
| `marker` | `marker`, `markers` | `issue-marker`, `marker file` | "marker file" for a file such as `.walk-approved`; issue-marker for the `ghi-<number>-<hex>` string; "warning line" for a line a program writes into a report; "delimiter" for text that marks where a section starts |  |
| `session` | `session`, `sessions` | `agent-session`, `session-handoff`, `tmux session` | agent-session for one running conversation; "tmux session" for the terminal's session |  |
| `the run` | `the run`, `a run`, `each run`, `one run`, `this run`, `that run`, `every run`, `the runs` | | cold-read-full-run or cold-read-cell for a review; "test run" for one run of tests; "workflow execution" for one pass through a multi-step workflow such as design-to-main; "invocation of <program>" otherwise |  |
| `the check` | `the check`, `a check`, `each check`, `this check`, `the checks` | | the specific kind: "test", "validation", "hook", "lint", "review" or "audit"; "a program that checks something" for the exit-code page's kind of program |  |
| `the minutes` | `the minutes`, `minutes document`, `walk's minutes` | `walk-minutes` | walk-minutes |  |
| `long` | `long`, `long-running` | `as long as`, `so long as`, `how long`, `however long`, `before long`, `long-lived` | the time in minutes, as in "10-plus-minute work", for a duration; the size in tokens, bytes or lines for a length |  |
| `it` | `it` | | the noun the pronoun stands for, unless the noun is in the same sentence and no other noun there could be meant; a pronoun with no noun behind it, as in "it is raining", stays | not checked |
| `its` | `its` | | the noun the pronoun stands for, unless the noun is in the same sentence and no other noun there could be meant; a pronoun with no noun behind it, as in "it is raining", stays | not checked |
| `they` | `they` | | the noun the pronoun stands for, unless the noun is in the same sentence and no other noun there could be meant; a pronoun with no noun behind it, as in "it is raining", stays | not checked |
| `this` | `this` | | where "this" is used as a pronoun, the noun it stands for, unless the noun is in the same sentence and no other noun there could be meant; a pronoun with no noun behind it, as in "it is raining", stays | not checked |
| `that` | `that` | | where "that" is used as a pronoun, the noun it stands for, unless the noun is in the same sentence and no other noun there could be meant; a pronoun with no noun behind it, as in "it is raining", stays | not checked |
| `or` | `or` | | "one or the other" or "one or both", wherever a reader could take "or" either way | not checked |

The pronoun rows and the `or` row apply to messages only; no program checks them.
