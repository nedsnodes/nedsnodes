---
issue: "[Refuse a negative agent update timeout, in `nn-systems/handoff/handoff-supervisor.py` and `scripts/agent-binary-update-under-lock.py`](https://github.com/nedsnodes/nedsnodes/issues/5556)"
---

# Refuse a negative agent update timeout, in `nn-systems/handoff/handoff-supervisor.py` and `scripts/agent-binary-update-under-lock.py`

## What is wrong

`nn-systems/handoff/handoff-supervisor.py` takes `--agent-update-timeout-seconds` as any integer and, before each launch, `update_agent_binary()` passes it to `run_agent_binary_update_under_lock()` in `scripts/agent-binary-update-under-lock.py`. That function skips the update only for 0. For a negative value it takes the update lock and starts the updater with `subprocess.run(command, timeout=<negative>)`, which kills it at once and raises `TimeoutExpired`; the function then prints that the update "was still running after -1s and was stopped" and returns 124. This was checked on main at aefa047ba.

The helper's own command line already refuses a negative `--timeout-seconds`: its `main()` exits 2 before it creates the lock, since pull request [Codex batch two: 25 reproduced fixes for GHIs 2476 and 1206](https://github.com/nedsnodes/nedsnodes/pull/5398), merged on 2026-11-29. The supervisor calls the function, not that `main()`, so its path stays open.

## Why it matters

A negative value cannot mean anything, yet the supervisor accepts it, never updates the agent binary, and reports each skipped update as an updater that ran too long, which points whoever reads it at the wrong cause. No work is lost: the agent launches on the installed version.

## Evidence

Codex reproduced it during the review of pull request 5398, whose changes do not cause it: [review comment](https://github.com/nedsnodes/nedsnodes/pull/5398#discussion_r4729197780) in [review 6100499110](https://github.com/nedsnodes/nedsnodes/pull/5398#pullrequestreview-6100499110). With a timeout of -1, the shared function took the lock, ran `subprocess.run` with `timeout=-1` and returned 124, on both that pull request's base and its head. Real runs were not searched for a negative timeout.

## What to do

Define one argument type in `scripts/agent-binary-update-under-lock.py` that accepts an integer of 0 or more and refuses a negative one with a message saying that 0 skips the update, and use it for the helper's `--timeout-seconds` and the supervisor's `--agent-update-timeout-seconds`. Remove the negative-value check that pull request 5398 added to the helper's `main()`. Have `run_agent_binary_update_under_lock()` itself raise `ValueError` for a negative timeout, so a caller that skips both parsers fails loudly instead of taking the lock.

GHI [The handoff-supervisor restarts itself on main's current code at each handoff](https://github.com/nedsnodes/nedsnodes/issues/2036) makes `--agent-update-timeout-seconds` a flag name the restarted supervisor passes on, and `nn-systems/handoff/tests/handoff-supervisor-restarts-itself-on-main-code-test.py` checks that it is passed; keep the flag's name and its acceptance of every value 0 or more.

Test it in the files that already exercise the helper: `nn-systems/handoff/tests/handoff-supervisor-session-launch-and-seat-lock-test.py` for the supervisor, `scripts/launch-claude-update-step-test.sh`, which already checks that the helper's command line refuses -1 before it creates the lock, for that command line, and `scripts/launch-claude-mac-test.py`, which loads the helper, for the function. `scripts/agent-binary-update-under-lock.py` has no test file of its own on main; give it one if none of these fits. The cases:
- both command lines exit 2 on `-1`, and the stderr of each holds the argument type's message, which passes only when the type, not a leftover check, refused the value;
- the supervisor still accepts 0 and a positive value;
- `run_agent_binary_update_under_lock()` called with -1 raises `ValueError` and creates no lock file.
