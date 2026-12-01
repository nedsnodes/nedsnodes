---
issue: "[The handoff-supervisor's heartbeat sentence raises TypeError on a non-string `last_poll_at`, which can end the idle sweep, in `nn-systems/handoff/handoff-supervisor.py`](https://github.com/nedsnodes/nedsnodes/issues/5863)"
---

# The handoff-supervisor's heartbeat sentence raises TypeError on a non-string `last_poll_at`, which can end the idle sweep, in `nn-systems/handoff/handoff-supervisor.py`

## Reproduction

On main at 97aaa7f3d, call `heartbeat_age_sentence` from `nn-systems/handoff/handoff-supervisor.py` on a supervisor state file holding `{"last_poll_at": 12345}`:

```python
import importlib.util, json, tempfile, pathlib
spec = importlib.util.spec_from_file_location("hs", "nn-systems/handoff/handoff-supervisor.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
p = pathlib.Path(tempfile.mkdtemp()) / "state.json"
p.write_text(json.dumps({"last_poll_at": 12345}))
m.heartbeat_age_sentence(p)
```

It raises `TypeError: fromisoformat: argument must be str`. Codex found the same thing while reviewing [pull request 5805](https://github.com/nedsnodes/nedsnodes/pull/5805) (finding a9eae0bfe581, review 6105535559). It passed the same state, with a matching process, to `supervisor_liveness_or_cannot_tell()`, and both the pull request's base and its nn-head-commit raised that error.

## What is wrong

`heartbeat_age_sentence` catches `OSError` when it reads the state file, and `ValueError` when it parses `last_poll_at`. A value that is not a string, such as a number, raises `TypeError` instead. Neither handler catches it.

`supervisor_liveness_or_cannot_tell` calls `heartbeat_age_sentence` only after it has found the supervisor's process, so the error throws that answer away. The idle sweep, `scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py`, calls `supervisor_liveness_or_cannot_tell` in `entry_not_found`, without a `try`. Codex reports that the error then stops the sweep before it logs the missed send, and before it reaches the agent-seats that come later in the sweep (unverified beyond Codex's report and this reading of the code).

The handoff-supervisor itself always writes `last_poll_at` as an ISO string (`handoff-supervisor.py:747`). A non-string value comes only from a damaged or hand-edited state file.

The root cause is that the same field has two parsers. `read_supervisor_heartbeat` in `nn-systems/handoff/agent-seat-state-records-reader.py` (lines 60-79) handles every bad case: a state that is not an object, an empty stamp, a `TypeError` or `ValueError` from parsing, a stamp with no timezone, and a stamp in the future. `heartbeat_age_sentence` parses the field again by itself and misses some of them.

## What to do

The agent-seat reboot-test owns this code. It makes `heartbeat_age_sentence` use the one shared parser, so that any value that cannot be read comes back as text in the message and the process answer stays. Its test runs the table of bad state values in `nn-systems/handoff/tests/agent-seat-state-records-reader-test.py` (around lines 91-98) through `supervisor_liveness_or_cannot_tell`, and checks that each one still returns the process answer.
