# Moving NedsNodes to nodes and state machines

This page is the project's overview and design document for turning the bulk of NedsNodes into state-nodes and state machines. It does not teach what a state machine is. It says how they relate to this project and its plans, and how the work will be done.

**Status.** Pending the user's review, in `docs/nedsnodes-wiki/queue/`: a wiki page needs the user's approval before it moves to `docs/nedsnodes-wiki/`. The work is filed as [GHI 5227, Move the whole project to nodes and state machines](https://github.com/nedsnodes/nedsnodes/issues/5227), and no state-runner, state-machine file or contract module is on main; what already exists, such as the shared command-line prefix of section 8 and the verdict-line function of section 12, is named as existing. It carries out the user-rulings of approval-walk nodes-design-forks-2026-11-21, whose items are in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/nodes-design-forks-2026-11-21.md` and whose walk-minutes are `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/nodes-design-forks-2026-11-21-minutes.md`; an item number below, such as "item 4", is an item of that approval-walk unless the sentence names another. A user-ruling dated 2026-11-24 or 2026-11-25 below is an item of approval-walk nodes-design-open-questions-2026-11-23, whose walk-minutes are `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/nodes-design-open-questions-2026-11-23-minutes.md`; the two rulings in step 7 of section 12 are items 11 and 12 of approval-walk nodes-design-open-questions-refreshed-2026-11-26, whose walk-minutes are `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/nodes-design-open-questions-refreshed-2026-11-26-minutes.md`. The approval page, `docs/nedsnodes-wiki/nedsnodes-which-changes-need-the-users-approval.md`, has on main an exception that covers this page: "An edit to a wiki page whose plan the user has approved, carrying out a general instruction he gave for that page, for each part of the edit that makes no decision he has not made; the commit message quotes his instruction, the agent brings him the other parts, and, unlike the other exceptions, the agent tells him in one line what changed." (user-ruling of 2026-11-24).

## 1. The goal

The user asked on 2026-11-21 to "organize as much as possible project into modules that get called from modules that are organized in a state machine like fashion", and for "a really clear design document" on how to turn "as much as possible of this Ned's Nodes project into actual nodes and state machines" that are "set up kind of like Unix modules, except strongly typed". A workflow such as an approval-walk, a cold read or a session-handoff becomes a set of state-nodes, most of them small programs, and a data file that says which state-node follows which. Code does the branching, counting, validation and storage. A model is called only for a judgment, except that plain steps stay in one prompt, as the fifth principle below says, and the user is one of the state-nodes.

Six principles follow from the user's words and rulings:

- **Every Python script is a strongly typed Unix tool.** A tool can fit into a state-machine without being a state-machine, and it never knows the state-machine or its next state-node (user's direction, 2026-11-23). The state-runner, the state-machine lint and the process wrapper are the programs that read state-machines; which programs keep a caller's format is entry 6 of [GHI 3065's GHI-MD](https://github.com/nedsnodes/nedsnodes/issues/3065).
- **Modular.** Each state-node has a typed input, a typed output and a fixed list of output states, so that it can be tested alone and reused.
- **State-machine concepts define the structure.** Branches, loops, nesting, parallel work and user interaction are all written in the state-machine file, in the standard concepts of a state machine (user-ruling of 2026-11-23).
- **Interactive agents mostly talk with the user.** The user's hope, 2026-11-22: "the made agents are mostly just interacting with me, and a lot of tasks are being delegated into the state machine". The mix of long-lived agents, specialized agents and fresh-agents is to be learned from use, and this design fixes no ratio.
- **Only where needed.** "We don't have to change everything just because it looks pretty." Plain programs stay plain, and a list of steps that neither branch, count nor fetch exact files or log lines stays in one prompt (item 6.2), as `CLAUDE.md`'s code-prompt-code bullet says on main.
- **One piece at a time.** "We don't need to turn this whole thing to a state machine all at once."

### 1.1 How this fits the project

The user's overview of NedsNodes, the repository's root `README.md`, describes "many modular building blocks that fit together", each block "one documented step in a big state machine, assigned to the actor that handles that step best". Its four actors are code, AIs, code-prompt-code and humans. It estimates that a robust SDLC needs more than 1,000 state-nodes and that NedsNodes has about 100. This page is the plan for making those blocks real: today most of them are programs and skills whose order lives in prose or in each program's own if-chains.

### 1.2 Work already planned that this page must fit

- **[GHI 2505, Pull requests, their reviews and approval-walks held as one state machine over one schema and one store, so code tracks their state and agents are handed only the steps that need judgment](https://github.com/nedsnodes/nedsnodes/issues/2505).** The user asked for it on 2026-11-03 and said "it's going to affect almost everything. Well, it's going to affect a lot". It plans to hold these records in one store, move them with one state-machine in code, and make the Markdown walk-minutes generated views; its design is still to be written and approved. It is a large part of this plan already written down, with real failures as evidence: a review decision kept in prose that the fix-round program could not see, and ten programs parsing `#next_to_present`. This page supplies what GHI 2505 leaves generic, namely the state-node contract built on GHI 3065's tool contract (section 3), the state-machine format and the state-runner. GHI 2505's state-machine uses this page's state-machine format, not design-to-main's state and transition tables. GHI 2505 supplies the records for its domain. GHI 2505 is not built first: the tool contract and state-runner are built first, then background work, then GHI 2505's approval-walk half as the first large state-machine, and its half for pull requests follows.
- **[GHI 972, A small HTTP service with SQLite on ned-box keeps one record of every agent-seat on both machines](https://github.com/nedsnodes/nedsnodes/issues/972).** Its nn-shared-database is GHI 2505's first candidate for that store.
- **[GHI 282, Build the design-to-main state machine: the Python machine, its per-state agent-instructions, and the nine items the design defers to the build](https://github.com/nedsnodes/nedsnodes/issues/282).** It moves onto the state-runner right after step 4 (section 12).

## 2. Terms

**cpc-node** and **cpc-tool**, the two kinds of code-prompt-code, are glossary terms on main, added by [PR 4325, Glossary: add cpc-node and cpc-tool as the two kinds of code-prompt-code](https://github.com/nedsnodes/nedsnodes/pull/4325). The term code-prompt-code stays, and `CLAUDE.md`'s code-prompt-code bullet does not name the two kinds: the glossary carries them. This design proposes the terms below for the glossary, in the pull request that builds each one:

- **state-machine**: a workflow's state machine, stored as one JSON file.
- **state-node**: one state's work in a state-machine. Its kind is code, cpc-node, user, state-machine or parallel (section 4).
- **output state**: the one name, from the state-node's fixed list, that a state-node ends in and that picks the next state-node.
- **state-runner**: the one program that starts, advances and records every state-machine.
- **state-machine-run**: one execution of a state-machine, from `start` to an end state.
- **state-machine-user-answer-node**: a state-node of kind `user`, whose work is the user's answer.

Each is a hyphenated phrase, one of the glossary's four forms for a project-term, except output state, which keeps its plain-English form (user's ruling, 2026-11-28).

## 3. A program is a typed Unix tool, and a state-node when a state-machine calls it

Every Python script is treated as a tool in the Unix tradition, with typed input and output. Most stay plain tools. A tool is a state-node only in a state-machine's file: the tool reads its input, does its one job, reports its output state and exits. It does not name a next state-node, read a state-machine file or know that a state-machine called it, so the same tool also runs by hand or in a pipe.

The tool contract itself, typed arguments and JSON output checked against a schema, is the subject of [GHI 3065, Wiki page on designing in-house tools so agents can give them input and read their output, and on wrapping third-party tools](https://github.com/nedsnodes/nedsnodes/issues/3065), whose work the agent-seat overall-cleanup carries out. This design sits on top of that contract and does not replace it. A tool that takes many inputs of the same kind, run by hand or as a state-node, follows the rule for repeated inputs that the user approved on 2026-11-28, which overall-cleanup is adding to GHI 3065's contract.

A state-node of kind `code` runs a typed Python program, checked by `mypy --strict` in an nn-test-suite (item 1). Rust comes in only for a program where a measurement shows Python too slow. Every Python file has a snake_case file name, so that Python can import it and mypy can follow it (item 2, widened to every Python file).

Each program a state-node runs follows one contract (item 3), built by one shared contract module from the program's dataclasses:

- `--schema` prints as JSON Schema the state-node's input, output and output states.
- `--help` states the one question the state-node answers.
- It reads JSON on stdin or from files named by flags, and takes subcommands as `git` and `gh` do.
- Under `--json`, which the state-runner always passes, it prints one JSON object on stdout, naming its output state in the field `output_state`; without `--json` it prints sentences on stdout, as the exit-code page says. Progress and errors go to stderr.
- Its exit code follows the exit-code page, `docs/nedsnodes-wiki/nedsnodes-how-a-program-reports-success-failure-and-findings-with-its-exit-code.md`: 0 yes, 1 no, 2 could not answer. On exit 0 or 1 the state-runner reads the one JSON object on stdout. On exit 2, or any exit code above 2 (the exit-code page says a caller reads a code above 2 as 2), or when stdout is not exactly one valid JSON object, as after a crash, the state-runner takes the output state `could-not-run`. The output state, not the exit code, picks the next state-node.

For example, `background-task-check` answers "Did the task finish?":

```json
{"output_state": "failed", "pid": 4182, "minutes_run": 47}
```

A model's answer that picks the next step gives one output state from a fixed list, so that a program can read it without interpreting prose. A missing or unlisted output state is a failure (item 6.3). A schema can check a value's form, such as that it is one of a fixed list, but not that it is true: a model can fill a required field with an invented value.

Unix conventions alone leave four things out, which the user asked this design to cover:

- **An output state richer than an exit code.** Under the exit-code page, an exit code answers one yes-or-no question. The typed JSON object on stdout carries the output state and the data, and diagnostics stay on stderr.
- **Safe re-running after a crash.** A pipe has no record of what finished. Each tool's `--schema` declares `idempotent: true` or `false`, and the contract module defaults to `false`. A state-node of kind `code` declares `idempotent` in its program's `--schema`; any other state-node declares it in the state-machine file; a state-node that declares nothing is not idempotent; the lint fails when a state-node of kind `code` declares it in the state-machine file. The `--schema` test suite runs each tool declaring `true` twice in a sandbox and fails when the second invocation's output or files differ. When a state-machine-run's record shows a state-node started and never ended, the state-runner runs it again only if it is idempotent; otherwise the state-machine goes to that state-node's `interrupted` transition, which the lint requires for a non-idempotent state-node.
- **Waiting without blocking.** A tool that starts a long job does not sit and wait; a state-machine that needs the user enters a `user` state-node (section 6). The tool exits with an output state such as `running`, the state-runner holds the state in the state-machine-run's record, and a later `next`, called by the state-runner's process wrapper (section 5) when the job ends or is stopped at its `timeout_seconds`, continues. A waiting state-machine-run therefore survives a session-handoff.
- **Branching.** A pipe is a straight line. The state-runner does the branching, from the output state and the state-machine file.

A program becomes a state-node by a thin state-node wrapper, a program that gives it the contract, or by conversion, whether the program is ours, a Unix tool or a third-party tool, and only where a state-machine needs it (user's direction, 2026-11-22). For example, `scripts/code-review-codex-cell.py` exits 0 even when it reports defects, so a state-machine needs a state-node wrapper, or a conversion, that gives it an output state.

## 4. What a state-machine is

A state-machine is one JSON file that lists its state-nodes and, for each output state, the next state-node (item 4). The user asked for standard state-machine concepts, and this format takes them from statecharts, the usual extension of state machines, as SCXML and XState use them:

| Concept | In the state-machine file |
|---|---|
| State-node kinds | `code`, `cpc-node`, `user`, `state-machine` (a nested state-machine) and `parallel` |
| Transition | `next`, a map from each output state to a state-node or an end state |
| Counter and loop limit | `loop` on a transition: the counter, its limit and where to go at the limit |
| Nesting | a `state-machine` state-node, whose child's end states are the state-node's output states |
| Parallel work | a `parallel` state-node, whose branches run and then join |
| User interaction | a `user` state-node |
| End state | a name beginning `end:` |

A transition has no general guard; a loop limit is the only condition on it, and a state-node that must choose from data reports a different output state. A counter is data the state-machine-run keeps. No counter state-node is needed (item 12). This example is a writer's cold-read loop, with item 12's limit of two rounds:

```json
{
  "state_machine": "document-write-and-cold-read",
  "start": "write",
  "state_nodes": {
    "write": {
      "kind": "cpc-node",
      "agent": "writer",
      "prompt": "writer-prompt.md",
      "idempotent": false,
      "timeout_seconds": 3600,
      "next": {"written": "cold-read", "question-for-user": "ask-user", "interrupted": "ask-user", "timed-out": "ask-user", "could-not-run": "end:failed"}
    },
    "cold-read": {
      "kind": "code",
      "program": "cold-read-fast-read",
      "timeout_seconds": 2400,
      "next": {
        "reported": {
          "to": "write",
          "loop": {"counter": "cold-read-rounds", "limit": 2, "at_limit": "end:ready-for-review"}
        },
        "interrupted": "end:failed",
        "timed-out": "end:failed",
        "could-not-run": "end:failed"
      }
    },
    "ask-user": {
      "kind": "user",
      "agent": "writer",
      "conversation": "user-facing-agent-inside-state-machine-node",
      "next": {"answered": "write", "stop": "end:stopped", "interrupted": "end:stopped"}
    }
  }
}
```

The example's time limits illustrate the format; a real state-machine's first time limits follow the guidance below.

The `agent` field names an agent that stays the same across the state-machine-run's rounds, so `write` resumes the same writer (section 7). The state-runner adds one to a loop's counter each time that output state occurs, and goes to `at_limit` when the count reaches the limit, so this example does at most two cold reads.

**Data between state-nodes.** The state-runner's `start` command takes the state-machine-run's input as JSON. A state-node's input on stdin is the previous state-node's output, unless its `input` field names an earlier state-node's output. A `state-machine` state-node passes its input to the child and returns the child's last output. A `parallel` state-node's output is one JSON object keyed by branch name. Every state-node except a `user` state-node sets `timeout_seconds`, and the lint fails one that does not; a program lists each state-node whose limit is far above or close to its slowest logged runs; a state-node stopped at its limit gets a record of its last output and whether it had gone silent; and each state-node that sets `timeout_seconds` maps `timed-out` to its own next state-node, such as one retry under a loop limit, or to an end state that sends the agent-seat's interactive agent one message (user-ruling of 2026-11-24). A `state-machine` or `parallel` state-node's `timeout_seconds` does not run while any `user` state-node inside it, at any depth, waits for the user. For the build, the user's guidance is that a first limit is the writing agent's estimate times about 4 ("we'll have to start with defaults, which can be very generous"), and that a state-node reports progress rather than a timer heartbeat, so that silence means no progress ("it shouldn't just be a timer heartbeat, it should be like a progress thing, and if it's no progress, it should stop emitting").

The state-machine lint, run as a test, reads each state-machine and fails when a state-node is unreachable, an output state has no transition, a loop has no limit and is not the loop through a `user` state-node that the next paragraph allows, a transition names a state-node that does not exist, an output's schema does not fit the input schema of the state-node that receives it, a non-idempotent state-node has no `interrupted` transition, or a tool imports the state-runner or reads a state-machine file (item 4, and section 3's rule that a tool does not know its state-machine). The lint needs the state-machine as data, which is why the user approved JSON over python-statemachine. The state-machine stays a JSON file run by the Python state-runner; a run yields by saving its state and exiting, as section 3 says under "Waiting without blocking", and no Lua is used (user-ruling of 2026-11-25).

A loop needs no count limit when it passes through a `user` state-node whose output states other than `answered` all go to end states; the lint fails any other loop without a limit, including a branch of the loop that skips the `user` state-node.

## 5. The state-runner

One state-runner has four commands:

- `start <state-machine>` creates a state-machine-run and prints its id.
- `next <state-machine-run>` runs `code` and `cpc-node` state-nodes itself until the state-machine ends, a state-node waits, as a state-node holding `running` or a `parallel` state-node's join does, or a state-node needs the agent-seat's interactive agent or the user, then prints that step and returns. It is also what notices a crash: it reads the state-machine-run's record and finds a state-node started and never ended.
- `answer <state-machine-run>` takes that state-node's output state and output JSON, and refuses any other output state or output that fails the state-node's schema.
- `stop <state-machine-run>` ends a state-machine-run that has not ended: it records `state-machine-run-ended` with `end:stopped`, an end state the state-machine file need not name, and then stops every state-node the run is running, those of nested and parallel state-machines included.

The state-runner validates each state-node's output against the input schema of the state-node that receives it, so no state-node repeats that validation. The state-runner's schema check rests on the user's approval of item 4; no state-node adds its own validation, and `CLAUDE.md`'s two conditions for a guard stay as they are. It counts every loop. The project will use one JSON Schema library, compared in section 5.1, which will replace the hand-written `answer_problems()` validator in `scripts/merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py`.

**Extraction.** Item 4 extracts the state-runner from two of the three existing step programs: the approval-walk's check program, `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, and the `next-step` of `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py`. The third, design-to-main's `scripts/design-to-main/design-to-main-state-machine.py`, moves onto the state-runner right after the state-runner is built, as section 12 says.

**Many state-machines at once.** Each agent can run one or more state-machines, so every state-machine-run keeps its own record and shares no in-memory state with another.

**Parallel work.** The user described this as "Lua-like cooperative multi-threading". A `parallel` state-node starts its branches as child processes. No state-runner process waits at the join: `next` records the branches and returns, and a later `next` collects those that finished. A timeout on each branch catches a process that dies or never returns. The state-node ends in `all-succeeded`, `some-failed` or `timed-out`. For example, a cold-read-full-run would start its cold-read-cells this way. A state-machine-run that waits is resumed by the work it waits on: each process the state-runner starts runs inside the state-runner's process wrapper, which stops it at its time limit, records its result and calls `next`, `next` sends the agent-seat's interactive agent one message when the next state-node needs it, a `user` state-node is resumed when the agent hands the state-runner the user's reply, and no scheduled job polls state-machine-runs (user-ruling of 2026-11-24); when an agent-session starts, code also calls `next`, as "Handoff and restart" says. How a state-machine treats a failed or late branch of its parallel state-node, such as whether five of seven cold-read reports are enough, is decided when that state-machine is designed, not by one rule for every parallel state-node.

**Handoff and restart.** When an agent-seat's agent-session starts, after a session-handoff or a restart, code calls `next` on each of that agent-seat's unfinished state-machine-runs and lists them for the agent-session.

### 5.1 Choosing the JSON Schema library

The state-runner holds each state-node's schema as a JSON document, because a state-node is a separate process and can be a wrapped outside tool. So the library must validate data against a JSON Schema document. Facts below were read from PyPI and from a trial install on ned-box's Python 3.14 on 2026-11-23.

| | python-jsonschema | Pydantic |
|---|---|---|
| Latest release | [4.26.0](https://pypi.org/project/jsonschema/), 2026-01-07 | [2.14.4](https://pypi.org/project/pydantic/), 2026-11-19 |
| Standards support | [Full support for Draft 2020-12](https://python-jsonschema.readthedocs.io/en/stable/), 2019-09, 7, 6, 4 and 3; validated a sample contract in the trial | [Generates JSON Schema from Python types](https://docs.pydantic.dev/latest/concepts/json_schema/); its documentation describes no validation against a schema document |
| Dependencies | 4 direct: `attrs`, `jsonschema-specifications`, `referencing`, `rpds-py` (compiled) | 4 direct: `annotated-types`, `pydantic-core` (compiled), `typing-extensions`, `typing-inspection` |
| License | MIT | MIT |
| Static typing | No `py.typed` in the package; needs the separate [`types-jsonschema`](https://pypi.org/project/types-jsonschema/) stubs for mypy | Ships `py.typed` |
| Builds a schema from a dataclass | No: the shared contract module needs a small generator | Yes |

Pydantic is the stronger choice inside one Python process, and it would save the small generator. It does not do the state-runner's job, which is validating a JSON document against a schema document, without a second library. The project's one JSON Schema library is python-jsonschema, the PyPI distribution `jsonschema`, at 4.26.0, to be pinned in `nn-systems/general-tools/python-libraries-pinned-requirements.txt` by the pull request whose program first imports it, with `types-jsonschema` for mypy.

**What is installed today.** ned-box's default `python3` has `jsonschema` 4.19.2 from the Ubuntu package `python3-jsonschema`, installed automatically as a dependency of `cloud-init-base`. No program in the repository imports it and the pinned requirements do not list it, so the project cannot rely on that copy. Whether the Mac has it is not known: ned-box's key on the Mac admits only a fixed set of requests, none of which reports this.

## 6. The user is a state-node

The user-ruling of 2026-11-23: "the user is a node. So the way nodes declare whether they need to talk to the user is by inserting a state which will trigger a user interaction". Where a state-machine needs the user, the state-machine enters a `user` state-node, and the state-node's agent turns the user's answer into one of the state-node's output states (section 7). Whether a state-machine talks with the user is therefore visible in its file, and a lint can list every such place.

A state-machine-user-answer-node names who holds the conversation, in its `conversation` field:

- `user-facing-agent-inside-state-machine-node`, the default: an agent inside the state-node talks with the user, so the conversation does not "jump way outside the node".
- `agent-seat-interactive-agent`: the agent-seat's interactive agent holds the conversation, for a case where that agent has the context. The user's example is an approval-walk.

**A design conversation stays inside its state-node.** While a design is written, the user talks with an agent made for that design, which the state-runner launches (item 9.3, where the user chose the alternative, D).

**How the user reaches that agent.** The user works through Remote Control, which `claude --remote-control` enables, and expects that a `claude -p` agent-session will not appear there. The proposed mechanism starts the agent as `claude -p` with a known agent-session id. When the state-machine-run reaches a state-machine-user-answer-node, the state-runner opens the same conversation with `claude --resume <id>` in a tmux window, as the agent-seats run, so that it shows in Remote Control. When the user is done, the agent calls the state-runner's `answer` with the output state, and the state-runner closes the window. A window closed without an `answer` is the state-node's `interrupted` output state.

This mechanism is untested. The first build step for state-machine-user-answer-nodes is a test on ned-box of three things: the resumed agent keeps the whole conversation, it appears in Remote Control, and the state-runner receives its output state when the agent calls `answer`. If the first build step's test finds that a resumed `claude -p` agent does not appear in Remote Control, or does not keep its whole conversation, the state-runner starts an interactive `claude` in a tmux window when the state-machine reaches the `user` state-node, and closes it after that agent calls `answer` (user-ruling of 2026-11-24 for Remote Control). When its `conversation` is `user-facing-agent-inside-state-machine-node`, a state-machine-user-answer-node names in its `agent` field, as a `cpc-node` does, the agent whose conversation the state-runner reopens; when it names none, or that agent has not run, the state-runner starts an interactive `claude` in a tmux window instead. The reopened or new agent opens by asking the user the question in the state-node's input.

## 7. Who does each step

This section names the steps that need judgment, as `CLAUDE.md` requires. Everything else is code.

| Step | Needs judgment? | Who does it |
|---|---|---|
| Launch agents, order state-nodes, count rounds, validate output, store state, retry, time out | No | The state-runner |
| Talk with the user, decide what to ask | Yes | The agent the state-machine-user-answer-node names |
| Decide | Yes | The user |
| Write and revise a document | Yes | A writer agent |
| Review a document or code and report findings | Yes | A reviewing agent |
| Pick an output state where the choice is a judgment | Yes | The state-node's agent, from its fixed list |
| Say whether a program should become a state-node | Yes | The agent reviewing that program (section 11) |

Each writer and each reviewing agent starts as a fresh-agent and stays the same agent for later rounds on that document, up to the loop's limit, as design-to-main's rule that an agent lives through its design version already says (`docs/design-to-main/design-to-main-state-machine.system.design.md`, §1, user-ruled 2026-09-11); the writer's limit is item 12's. A writer revises its own text from the cold-read reports. A cold-read-cell is not such a reviewing agent: the cold-read program starts fresh cold-read-cells each round, as the glossary's cold-read-cell is a fresh-agent. A pull request's fix-round is one forked subagent from its first step to its push, which the author dispatches as `scripts/pull-request-fix-round-author-brief-from-blocking-findings-and-one-commit-every-finding-answered-check.py` prints. The state-runner, not the writer, counts cold-read rounds, and after the second round the document moves on whatever that read reports (item 12).

## 8. Plain step lists stay in one prompt

The test the user approved in item 8 compared one prompt listing every step with one `claude -p` turn per step in the same agent-session. It used plain steps and three test runs of each way at each length (report: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/MD-skills/nodes-design/prose-vs-session-turns-test-2026-11-22/report.md`):

| Steps | Cost, one turn per step against one prompt | Tokens | Wall time |
|---|---|---|---|
| 4 | 1.14× | 1.95× | 1.7× |
| 8 | 1.29× | 2.69× | 2.1× |
| 16 | 1.54× | 3.36× | 2.5× |

Ratios are of medians. Both ways did every step correctly in all 18 test runs, so these easy steps showed no difference in reliability. The test did not measure what code adds, such as validating each step's result, retrying one step or resuming after a crash. Plain steps that one agent does in order, and that neither branch, count nor fetch, stay in one agent prompt. A state machine ends that prompt, and starts a new cpc-node or a new turn, only after a step whose output code must check, or that code must be able to retry or resume after; the plain steps that follow go in the next prompt (user-ruling of 2026-11-25).

Every program that starts `claude -p` passes `--strict-mcp-config` through the shared command-line prefix, `nn-systems/general-tools/claude-code-headless-run-command-line-prefix-with-no-connectors-and-explicit-permission-mode-common.py`, which step 1 of section 12 renames. With the account's connectors on, one 8-step test run cost $3.86, against $0.10 to $0.13 with them off.

## 9. The record and the log

The user asked to log "the beginning and end of each state", what is passed in and out, and time and tokens, modelled on agent-session JSONL files. Item 4 asks for an append-only record of each state-machine-run. This design makes them one file, a JSONL file per state-machine-run, which is both the state the state-runner resumes from and the log for analysis.

Each line is one event: `state-machine-run-started`, `state-machine-node-started`, `state-machine-node-ended`, `state-machine-user-question-asked`, `state-machine-user-question-answered` or `state-machine-run-ended`. A `state-machine-node-ended` line carries the state-node, output state, exit code, duration, tokens, a hash and path of the input and output, and for a `cpc-node` state-node its agent-session id and JSONL path. Each state-machine-run's record is one JSONL file in the log-store on ned-box; a state-machine-run on the Mac waits while ned-box cannot be reached. GHI 2505's store can read these files, and they stay as the log.

## 10. First use: background work across a session-handoff

The user approved this first use on 2026-11-21 (item 67 of approval-walk md-skills-questions-waiting-2026-11-05, walk-minutes `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/md-skills-questions-waiting-2026-11-05-minutes.md`). Today a reincarnate-seat kills the background work the agent-session started without detaching it, so the handoff-deferral holds the session-handoff while the agent-session sits at high context.

- **Work that can detach.** A background Bash command on a list kept in code, such as the cold-read grid, is started detached by a hook that matches the list, so no agent has to remember to detach it and the command no longer holds the session-handoff. A test on ned-box on 2026-11-14 UTC showed that a command started with `setsid nohup` survives `claude -p` exiting, while a plain background command is killed (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/session-dialogs/ned-box/-home-nedlern-agents-MD-skills/a104c6d6-8927-4fd8-9232-bb97b919caf6-dialog-complete.md`, line 59). The handoff-supervisor passes each one to the successor as a state-machine-run whose first state-node is `background-task-check`.
- **Work that cannot detach.** A subagent or a run of Claude Code's Workflow tool, which the handoff-system design calls a workflow, keeps the handoff-deferral and the rerun of a killed task, which item 44.2 of approval-walk md-skills-questions-waiting-2026-11-05 approved.
- **Both at once.** The session-handoff waits only for the work that cannot detach. The successor receives the detached work as state-machine-runs and the rest through the existing fields.

Proposed transitions for `background-task-check`:

| Output state | Next |
|---|---|
| `finished` | End: the successor reads the output |
| `failed` | Rerun the task once under a loop limit if it is declared idempotent, and bring it to the agent if the rerun fails too; bring a task that is not declared idempotent to the agent at once |
| `running` | The state-runner holds the state; the detached task runs as a state-node with its own `timeout_seconds`, inside the wrapper that stops it at that limit and calls `next` when it ends (section 5) |
| `timed-out` | `background-task-check` itself was stopped at its own `timeout_seconds`: report to the agent, without a rerun |
| `could-not-run` | Report to the agent |

Item 67 of that approval-walk also promised a report of how long session-handoffs were held at high context, from past records. That report is not yet written (section 12, step 5).

## 11. Reviewing every program

The user expects to "review pretty much every Python's and script we've got to see where it fits". The review records each program's one outcome in a ledger file, and a test lists every program without one:

- **Stays a plain program or cpc-tool.** Most programs that no state-machine calls.
- **State-node.** A state-machine calls it, and it becomes a state-node by a wrapper or by conversion, as the last paragraph of section 3 says.
- **Part of a state-machine.** Its step order moves into a state-machine file, one program at a time.

A program adopts the shared contract module when entry 7 of GHI 3065's GHI-MD says, whatever its outcome here, and the ledger's contract state records whether it has.

The state-and-node inventory of 2026-11-22 (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/MD-skills/nodes-design/state-and-node-inventory-2026-11-22/reconciled-inventory.md`) is the starting list. It found that some states have no handler, that seven have conflicting handlers or definitions, and that the approval-walk, follow-up and fix-round are if-chain state-machines. These are the candidates the user named:

- where a new file goes, what its directory is, and whether a directory or file needs renaming;
- the name check, and the differing rules for different Markdown files;
- the sequences of cold reads and reviews, for prose and for code;
- the session-handoff's steps and states.

**Conflicts and states nothing acts on.** Each conflicting definition of a state is reduced to one, such as frozen-head's three definitions and the finding category's four spellings. Each state nothing acts on either gets a handler or is deleted, and the target is none left. The user expects these are "holes in our design", some obsolete.

**Proposed state lint.** One registry file lists each state outside a state-machine: its name, the thing it sits on, its one defining file and its handler. For a state in a state-machine, the state-node's `--schema` and the state-machine file already hold those facts, and the state lint reads them there. A test fails when a registered state has no handler or has a second definition, and when a state literal the state lint recognizes is not registered. The inventory's current exceptions start in a list in that file, and the state lint compares the list with the copy on `origin/main` and fails on an added entry, so the state lint can merge before the cleanup ends and reaches zero exceptions when the cleanup does.

## 12. Proposed order

The user has no "strong opinions" on order beyond easy parts first. Each step is one or more pull requests, and each pull request leaves the project working:

1. Finish the shared-module rename, then give every other Python file a snake_case name the same way, then, in a pull request of its own, switch every importlib load to plain `import`, with each loaded file's directory on Python's search path, which a shared mypy setting also lists.
2. Take the shared contract module from overall-cleanup's work on GHI 3065, which builds it; the nodes work starts on it once it is on main. GHI 3065's contract module builds section 3's input schema and `idempotent` field; which pull request builds the twice-run `--schema` test suite is not yet settled.
3. Build one shared fresh-agent call on the shared command-line prefix. Ten programs now use that prefix, but each reads the agent's answer its own way.
4. Build the state-runner and the state-machine lint of section 4, extracted from the two step programs, with the JSONL record.
5. Build the first use, background work, and write the report on session-handoffs held at high context.
6. Test the state-machine-user-answer-node mechanism of section 6.
7. Move approval-walks onto the state-runner, as GHI 2505's approval-walk half, then cold reads and reviews, then GHI 2505's pull-request half. The approval-walk's bookkeeping moves into code, and out of `/walk-me-through`, when approval-walks move onto the state-runner; the walk check program gains no step chain before then, and [GHI 3896, Move approval-walk bookkeeping from the walk-me-through skill into the walk check program](https://github.com/nedsnodes/nedsnodes/issues/3896) stays open, listing the steps proposed for the state-runner to take over; if the nodes design is not approved, GHI 3896 can still be built as it stands. Each approval-walk item gets a lasting id from its record when approval-walks move onto the state-runner, with no `#approval_walk_item_id <id>` line, written into each item of the walk-document, before then.
8. Review the remaining programs a few at a time, as section 11 says.

**design-to-main.** Right after step 4, design-to-main moves onto the state-runner as a state-machine, as section 11's outcome "Part of a state-machine" says. Its state table of 78 rows and its scenarios become the state-runner's hardest test. The rest of its build stays in [GHI 282, Build the design-to-main state machine: the Python machine, its per-state agent-instructions, and the nine items the design defers to the build](https://github.com/nedsnodes/nedsnodes/issues/282).

**Testing.** Each step carries its tests. The state-runner's tests cover every output state the state-runner takes itself, a loop reaching its limit, a nested state-machine, a parallel branch that fails and one that times out, resuming a state-machine-run from its record, and refused answers. Each failure path is caused in a test, as `CLAUDE.md` requires. One shared function prints a test file's last line and exits with its code: `END <UTC time> passed=<N> failed=<M> #nc_test_suite_pass`, `#nc_test_suite_fail` or `#nc_test_suite_could_not_run`, with exit 0, 1 or 2 to match, as in `END 2026-11-24T23:10:02Z passed=12 failed=0 #nc_test_suite_pass`. The lint is tested on one bad state-machine per rule.

## Deferred-decisions

Each line names cases the build or later evidence settles, as the glossary's entry for Deferred-decisions says. Whoever settles a case writes the decision into the section it belongs to and removes that case from its line, and the line once none is left.

- How the `agent` field binds to an agent-session id so that `write` resumes the same writer, and what happens when that agent-session is gone.
- How `next` delivers its one message to the agent-seat's interactive agent, which agent-seat that is when a subagent or a program started the state-machine-run, what happens when that agent-seat is mid-handoff, and how a state-machine file marks the end states that send it.
- Whether `could-not-run`, which the state-runner takes itself, and `interrupted` on an idempotent state-node, count in every state-node's fixed list for the lint's rule that an output state has no transition.
- The output state the state-runner takes when a state-node's JSON names a missing or unlisted output state, fails the receiving state-node's input schema, or disagrees with the exit code, and how output sent to an end state is checked.
- How `next` tells a state-node that crashed from one still working, such as a state-node within its limit, a state-node holding `running`, an open `user` window or a parallel branch's sibling, and the limit on reruns of an idempotent state-node that crashes each time.
- How a state-node reports progress on stderr, in what form, how long a silence counts as "gone silent", and which output a stopped state-node's record keeps.
- Which of GHI 2505's store and the JSONL record is the source of truth for an approval-walk's state once both exist.
- A loop counter's scope, and whether it resets when an outer loop enters its loop again.
- How a `state-machine` state-node's input reaches its child's first state-node, how the child's `end:` names become the parent's output states, and how a `state-machine` or `parallel` state-node's limit relates to the limits inside it.
- What a state-node receives after a state-node that ended in a state the state-runner took itself, how `input` names one occurrence of a state-node the run visited twice, and how one input schema covers several senders.
- Where state-machine files live and how they are named, how `program` and `prompt` resolve to files, which fields name a `state-machine` state-node's child and a `parallel` state-node's branches, and where a `cpc-node`'s and a `user` state-node's schemas come from.
- The `parallel` state-node's output state when its branches end in a mix of failure and timeout, what its output holds for a failed branch, and whether it stops running siblings once one fails.
- How two calls of `next` or `answer` on one state-machine-run at once are kept from interleaving.
- How `start` takes the state-machine-run's input, how `answer` takes its output state and output JSON and names the waiting state-node when two state-nodes wait, what `answer` does on a state-machine-run with no waiting state-node, and what `next` prints when the state-machine ends.
- The record's file name and layout in the log-store, each event's fields, where input and output payloads are kept, and how the state-runner reads a record whose last line was cut short.
- How a state-machine-run on the Mac writes its record to the log-store, and what resumes it once ned-box can be reached again.
- How the `--schema` test suite gives each idempotent tool its input, and what it compares, so that a tool whose output reports a changing subject, such as `background-task-check`'s `minutes_run`, still passes.
- The thresholds, schedule and reader of the program that lists state-nodes whose limit is far above or close to their slowest logged runs.
- How the hook that detaches a background command puts it under the state-runner's process wrapper, and who creates its state-machine-run.
- Which code the state-runner takes from the two step programs, and whether those programs move onto the state-runner at step 4 or later.
- The state registry file's path and row format, how the state lint recognizes a state literal, and what it compares against before the file is on `origin/main`.
- The path and row format of the one ledger file of entry 7 of [GHI 3065's GHI-MD](https://github.com/nedsnodes/nedsnodes/issues/3065), which files are a Python program that gets a row in it, and where the outcome of a program that is not Python is recorded.
- What the state-runner does when a `user` state-node's `agent` field names an agent that no `cpc-node` of the state-machine file uses.
- What `idempotent: true` means for a `cpc-node`, `user`, `state-machine` or `parallel` state-node, and how it is tested.
- When the JSON Schema library replaces `answer_problems()` in `scripts/merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py`.
- What `start` does with a state-machine that is missing, unreadable or fails the state-machine lint, and how the state-machine lint reports a state-machine file that is not valid JSON or lacks `start`, `state_nodes` or `next`.
- How the state-machine lint decides that an output's schema fits the receiving state-node's input schema, whether a state-node name may begin `end:`, and how it finds a loop through nested state-machines that call each other.
- Which values `timeout_seconds` accepts, and which output state the state-runner takes when a state-node is stopped at its limit and also exits abnormally.
- Whether the state-runner also checks a state-node's output against that state-node's own output schema, which output it checks when the receiving state-node's `input` names an earlier state-node, what a state-node receives when that earlier state-node was not visited, and whether the output passed on keeps its `output_state` field.
- How a state-machine file names a program's subcommand and its flag-named input files, and which question `--help` states for a program with subcommands.
- Whether `answer` runs the following state-nodes as `next` does, who notices a `user` state-node's window closed without an `answer`, and when the window closes if `answer` refuses the output.
- How the state-runner's process wrapper stops a state-node's own child processes at its limit, what a `parallel` state-node does when one branch fails to start or the state-machine cannot start every branch at once, and what makes a branch succeed or fail.
- What the state-runner does when an append to the record fails while ned-box can be reached, and how it keeps the outcome of a state-node that ends while the Mac has lost ned-box.
- What the state-runner does while an emergency stop is in force.
- What a waiting state-machine-run follows when its state-machine file changes before it resumes.
- Whether the state-runner built at step 4 has `user` state-nodes before step 6's test, and what step 6 must leave built besides the test.
- Which agent-binaries step 3's shared fresh-agent call covers, and whether step 3 also moves the ten programs onto it.
- The report on session-handoffs held at high context: its records, its date range, and where a held interval begins and ends.
- How the state lint treats one state name used by two things, an exception whose conflict is gone, and an `origin/main` copy older than the remote's.
- How an approval-walk item numbered before the move binds to its lasting id, so that a late answer reaches the right item.
- Which flags the state-runner passes to the `claude --resume` and interactive `claude` it starts for a `user` state-node, since the shared command-line prefix covers only `claude -p`.
- How a `cpc-node` hands the state-runner its output state and output JSON, and which output state a `user` state-node takes when the state-runner cannot start its tmux window or `claude`.
- How the state-machine lint detects that a tool reads a state-machine file, which programs, such as the state-runner and its process wrapper, its rule exempts, and which senses of "state" the state lint's registry covers.
