---
issue: "[The Codex review cell passes the reviewer instructions and the pull request description as one argument, which Linux refuses past 131,072 bytes](https://github.com/nedsnodes/nedsnodes/issues/5883)"
---

# The Codex review cell passes the reviewer instructions and the pull request description as one argument, which Linux refuses past 131,072 bytes

## What is wrong

`scripts/code-review-codex-cell.py` gives Codex the reviewer instructions and the pull request's description as one command-line argument, `-c developer_instructions=...`, built by `developer_instructions_override`. Linux refuses to start a program when any one of its arguments reaches 131,072 bytes, counting the closing null byte, and the start fails with `[Errno 7] Argument list too long` (E2BIG).

The program caps the description at `PULL_REQUEST_DESCRIPTION_MAXIMUM_BYTES`, 64 KiB, but it applies the cap before the text is escaped for TOML. Escaping doubles each backslash, so a description heavy in backslashes passes the cap and still makes the argument too long. In a reproduction by the Codex reviewer on PR 5834, a 62,000-byte description of backslashes gave a 135,917-byte argument and the E2BIG error.

When that happens, the Codex review of the pull request does not run.

## Why it is not fixed yet

[PR 5834, "agy and codex launchers take the prompt on stdin, not as one argument; E2BIG is no longer agent-binary-missing"](https://github.com/nedsnodes/nedsnodes/pull/5834) moved the prompt of the agy and codex launchers onto stdin, which has no such limit. It left this launcher as it was, because here the text is passed as a setting, `developer_instructions`, and not as the prompt. The docstring section "THE PULL REQUEST'S DESCRIPTION" in `scripts/code-review-codex-cell.py` records that the setting reaches the review only when it is placed after `review`. PR 5834's description names this as a root cause not fixed, with this issue as its follow-up.

## What to do

Move the reviewer instructions and the description off the command line, into a channel that still reaches the review: the docstring's placement note says a setting reaches it only after `review`. Sending them on stdin as the prompt is not that channel, because the docstring records that a prompt cannot be combined with `--base` and loses Codex's built-in review rubric. Writing them to a file that the setting names, inside a directory the read-only permission profile lets Codex read, is one channel to try. The review must still run with its rubric and its `--base` or `--commit` flag.

Test it with a fake `codex` on `PATH` that records its arguments and what it reads. The test passes an instructions-and-description text over 131,072 bytes after escaping, then shows three things: no argument holds the text, every argument is under 131,072 bytes, and the whole text arrives through the new channel.

Until that lands, a check just before the launch can measure each argument as its UTF-8 length plus one and, when one reaches 131,072, stop with a message naming the cause instead of failing with E2BIG. This replaces the 64 KiB description cap as the guard, because the cap counts the description before escaping and leaves the reviewer instructions out.
