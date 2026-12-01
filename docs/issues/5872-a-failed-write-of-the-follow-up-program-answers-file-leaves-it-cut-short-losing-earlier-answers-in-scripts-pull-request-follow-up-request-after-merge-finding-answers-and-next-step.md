---
issue: "[A failed write of the follow-up program's answers file leaves it cut short, losing earlier answers, in `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py`](https://github.com/nedsnodes/nedsnodes/issues/5872)"
---

# A failed write of the follow-up program's answers file leaves it cut short, losing earlier answers, in `scripts/pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py`

## Reproduction

This reproduction is injected. No real case is recorded: the Claude reviewer found none in its review of [PR 5775](https://github.com/nedsnodes/nedsnodes/pull/5775), and ned-box's disk is 34% full (`df -h /home/nedlern`, 2026-11-30).

On main at c40dcbcc7, a script that imports the program writes an answers file that holds one answer. It then makes `pathlib.Path.write_text` write the first 20 characters and raise `OSError(ENOSPC)`, and calls `write_json` again with two answers:

```
before: {'answers': {'1': {'link': 'https://example/pull/1', 'branch': 'b1'}}}
raised: StepFailed could not write .../answers.json: [Errno 28] No space left on device
after: '{\n  "answers": {\n   '
json.loads: JSONDecodeError Expecting property name enclosed in double quotes: line 3 column 4 (char 20)
```

The answer for finding 1, which was on disk before the call, is gone along with the new one. Codex reproduced the same failure the same way in its review of [PR 5775](https://github.com/nedsnodes/nedsnodes/pull/5775) (review 6105578604, finding d7f5557a9642). Its report: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5775-9002953f/codex-code-review-report.md`, lines 13-18. In Codex's reproduction, the next read printed `could not read /review-fixture/answers.json: it is not the JSON this program writes`.

## What is wrong

The program keeps each pull request's follow-up answers in an answers file. `write_text` (line 393) calls `path.write_text(text)`, which truncates the file before it writes. Every state file the program writes goes through it: the answers file and the branches file through `write_json` (line 418), and the file of saved findings directly (line 431). When a write fails partway, the file holds part of the new JSON. Every answer it held before the write is lost.

The program reports the failed step, but not the loss. At line 704, the handler that [PR 5775](https://github.com/nedsnodes/nedsnodes/pull/5775) added says the link was not recorded and tells the agent to rerun once the cause is fixed. Freeing disk space does not repair the file, so the rerun stops at the read, and the answers the file held must be given again by hand.

## Why it matters

The answers file is the record of which findings an author has answered and with which pull request. Losing it loses work, and the failure report does not say what the failed write changed.

## What to do

The owner is reboot-test, whose follow-up program this is.

1. Fix the root cause in `write_text`, so that it covers every state file: write the new text whole to a temporary file, then replace the old file with it, and remove the temporary file when either step fails, so that a failed write leaves the old file as it was. Item 3 of [GHI 1123](https://github.com/nedsnodes/nedsnodes/issues/1123), "Agents reuse what the project has already solved", plans one shared helper for this in `nn-systems/general-tools/`, built on `tempfile.mkstemp(dir=<the target's directory>)` and `os.replace`. A search of `nn-systems/general-tools/` for "atomic", "replace" or "temp" on 2026-11-30 found no such helper. Build it as that item describes, or use it if it merges first, rather than write another copy.
2. Give the fix a test that injects a partial write into `write_text` and checks, for the answers file, the branches file and the file of saved findings, that the old content survives and that the failure is reported.
