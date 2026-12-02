---
issue: "[agy silently cuts a prompt longer than 191,985 bytes and exits 0, so the agy launchers refuse such prompts](https://github.com/nedsnodes/nedsnodes/issues/5841)"
---

# agy silently cuts a prompt longer than 191,985 bytes and exits 0, so the agy launchers refuse such prompts

## The defect that stays

agy, the Antigravity command-line program that gives this project Gemini, hands the model only the first 191,985 UTF-8 bytes of a stream-json user message. It cuts a longer prompt without a word on stderr or in its output stream, and still exits 0. A few bytes over the limit it drops the end; from 192,000 bytes on it keeps the first 191,579 bytes and shows the model a `<truncated N bytes>` marker. A caller that trusts the exit code gets an answer to a prompt it did not send. For example, the ruling-judge benchmark sends Gemini prompts that hold the N newest messages of a test case; at N = 169 a prompt reaches 881,332 bytes (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/ruling-judge-benchmark-2026-11-24/measurements-2026-11-25/measurements-for-md-skills-2.md`), and a cut prompt would be scored as a model miss.

The cause is inside agy, outside this project. Pull request [agy launchers refuse a prompt longer than agy reads whole (stacked on #5834)](https://github.com/nedsnodes/nedsnodes/pull/5840) works around it. Once merged, every launcher that hands agy a prompt through `agy_command_arguments_and_stream_json_stdin_line_build_for_prompt` in `nn-systems/cold-read/cold-read-agy-cell.py` refuses a prompt over `AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES`, with exit 64, before agy starts. Those launchers are the cold-read agy cell, `scripts/run-gemini-task-from-brief.py` and `nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py`. Every other program in the repository that runs agy goes through one of them: `grep -rln '"agy"' --include=*.py`, leaving out tests, finds only those three, `nn-systems/cold-read/cold_read_cell__common.py` and `nn-systems/cold-read/cold-read-grid.py`, which run the cell, and `scripts/new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py`, which runs the empty-home launcher. The refusal costs work too: a prompt over the limit cannot be run on Gemini at all. Its caller must cut the prompt or run it on codex.

## Evidence

All runs were observed on ned-box with gemini-4-hydrogen-low, through the cold-read agy cell's bwrap prefix, with a prompt of an exact size whose last bytes are a canary word the model must repeat.

- agy 1.5.16, 2026-11-24: whole at 191,985 bytes three times; 191,986 bytes and longer cut, exit 0. Newline and space fillers were cut at the same prompt sizes, so the limit is on the prompt's own bytes. Records and `notes.md`: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/agy-user-message-cut-size-bisect-2026-11-24/`.
- agy 1.5.20, 2026-11-29: whole at 191,985 bytes twice; 191,986 cut by its last byte twice; 192,000 and 203,308 cut; every run exit 0. The limit did not change. Records: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/agy-user-message-cut-size-remeasure-on-agy-1.5.20-2026-11-29/`.
- agy 1.5.21, 2026-12-01: whole at 191,985 bytes twice; 191,986 cut by its last byte twice; every run exit 0. The limit did not change. Records: `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/agy-1-5-21-prompt-limit-probe-2026-12-01/probe.log` and `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/agy-1.5.21-prompt-limit-recheck-2026-12-01/probe.jsonl`.
- Not tested: non-ASCII prompts, other models, the Mac.

## What to do

1. Whenever `nn-systems/cold-read/tests/cold-read-agy-cell-real-sandbox-test.py` fails because the installed agy's version is not `AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION`, do what its failure message says. It prints the exact command that runs `agy-user-message-cut-exact-size-probe.py` at the limit and one byte over, and which constant to change when the limit holds; the test stubs read it. Both constants are in `nn-systems/cold-read/cold-read-agy-cell.py`. When the limit has moved, find the new one with `agy-user-message-cut-size-bisect-probe.py`, in the same 2026-11-24 records folder, then confirm it with the exact-size probe. Add each new version's result to the Evidence section here. The limit is measured on ned-box only; a Mac whose agy is another version fails the same test, and its limit is unmeasured.
2. Find out whether agy has a way to report the cut, or a setting that raises the limit, and report the silent cut to agy's maintainers if no report already exists (unverified: no search of agy's issue tracker has been made).
3. Consider replacing the version check and the hand-run probe with a tracked test that sends prompts at the limit and one byte over and reports one of HOLDS, CHANGED or DISAGREE, so that only a change in agy's behaviour fails it, not every version bump.
4. When an agy version reads a longer prompt whole, raise the refusal's limit, and keep this issue open while agy still cuts silently above the new limit. When agy reports the cut itself, with a nonzero exit or a message, remove the refusal and close this issue.

## Next action

Do step 2: look for agy's public issue tracker or release notes, and record here whether the silent cut is already reported.
