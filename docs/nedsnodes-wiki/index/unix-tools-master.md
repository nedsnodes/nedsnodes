# unix-tools-master

<!-- Written by scripts/wiki-home-and-owner-index-pages-write.hack.py from docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json; edit the table, not this page. -->

Unix-style command-line tools and their conventions, tool-message-to-agent, general-tools, parsers and linters.

[Back to the wiki home page](../nedsnodes-home.md)

## Wiki and guide pages (2)

- [How a program reports success, failure and findings with its exit code](../nedsnodes-how-a-program-reports-success-failure-and-findings-with-its-exit-code.md)
- [How to write a tool-message-to-agent](../nedsnodes-how-to-write-a-tool-message-to-agent-such-as-a-hook-refusal-or-script-error.md)

## GitHub issues (GHI-MDs) (24)

- GHI 41: [run-agent: one CLI to invoke a Claude or Codex agent headlessly from any caller (Python, shell, either runtime)](../../issues/41-run-agent-one-cli-to-invoke-a-claude.md)
- GHI 42: [Reference-integrity checker: links resolve and cited revision-paths exist — pure-code review check (and the home for what-else-can-code-check)](../../issues/42-reference-integrity-checker-links-resolve-and-cited-revision.md)
- GHI 710: [The Bash guards' shared shell reader does not read inside a double-quoted command substitution](../../issues/710-the-bash-guards-shared-shell-reader-does-not.md)
- GHI 956: [Every refusal and warning a program hands an agent says why and what to do instead](../../issues/956-every-refusal-and-warning-a-program-hands-an.md)
- GHI 956: [Part two: the messages of the git hooks that run at commit and push](../../issues/956-part-two-the-git-hooks-messages.md)
- GHI 1043: [The style-guide-word-checker misses prose and flags code in six Markdown shapes](../../issues/1043-the-style-guide-word-checker-misses-prose-and.md)
- GHI 1196: [Replace the hand-written parsers in the project's hooks and scripts with real parsers](../../issues/1196-replace-the-hand-written-parsers-in-the-project.md)
- GHI 1532: [Shared shell reader drops words after closing redirection; force-push guard misses --force](../../issues/1532-shared-shell-reader-drops-words-after-closing-redirection.md)
- GHI 1571: [`nn-systems/general-tools/bash-guards-verdict-changes-between-git-refs-on-recorded-commands-check.py` reads a stored file of distinct recorded command pairs, reuses main's readings and reads many commands in each new process](../../issues/1571-bash-guards-verdict-changes-check-reads-stored-command-pairs-and-reuses-main-readings.md)
- GHI 1683: [Shell command forms that pull request reviewers constructed and the Bash guards' shared shell reader misreads](../../issues/1683-shell-command-forms-that-pull-request-reviewers-constructed.md)
- GHI 1854: [Programs tell a broken branch reference from a branch with no commits yet](../../issues/1854-programs-tell-a-broken-branch-reference-from-a.md)
- GHI 1983: [Bash guards give every program they start a time limit of their own, so a program that never exits cannot hold up `nn-systems/general-tools/bash-guards-verdict-changes-between-git-refs-on-recorded-commands-check.py` for hours](../../issues/1983-bash-guards-give-every-program-they-start-a.md)
- GHI 2315: [The transcript search's ripgrep prefilter skips a transcript whose matching letter is written as a JSON \u escape, such as the letter İ written as \u0130](../../issues/2315-the-transcript-search-s-ripgrep-prefilter-skips-a.md)
- GHI 2393: [Fix the agent-facing string collector's scope rules for global declarations, comprehension targets and type parameters](../../issues/2393-base-the-agent-facing-string-collector-s-scope.md)
- GHI 2476: [Bring every program, test, help text and unbuilt design into line with the wiki page on how a program reports success, failure and findings with its exit code](../../issues/2476-bring-every-program-test-help-text-and-unbuilt.md)
- GHI 3065: [Wiki page on designing in-house tools so agents can give them input and read their output, and on wrapping third-party tools](../../issues/3065-wiki-page-on-designing-in-house-tools-so-agents-can-give-them-input-and-read-their-output-and-on-wrapping-third-party-tools.md)
- GHI 4720: [The tool-message-to-agent collector misses a module string constant that reaches a raise or print only by name](../../issues/4720-the-tool-message-to-agent-collector-misses-a-module-string-constant-that-reaches-a-raise-or-print-only-by-name.md)
- GHI 4959: [Printed git remedy commands ignore the reader's git-redirecting environment, through one shared helper](../../issues/4959-printed-git-remedy-commands-ignore-the-reader-git-redirecting-environment-through-one-shared-helper.md)
- GHI 5040: [Long jobs report each finished step, and callers stop a job only when no step comes for a set time, in place of fixed time limits](../../issues/5040-long-jobs-report-each-finished-step-and-callers-stop-a-job-only-when-no-step-comes-for-a-set-time-in-place-of-fixed-time-limits.md)
- GHI 5481: [Check that every Python file parses at the project's minimum Python, 3.11, and fix the two lines on main that do not](../../issues/5481-check-that-every-python-file-parses-at-the-project-minimum-python-3-11-and-fix-the-two-lines-on-main-that-do-not.md)
- GHI 5554: [Refuse a deadline too large for a subprocess timeout, in `scripts/run-codex-task-from-brief.py`](../../issues/5554-refuse-a-deadline-too-large-for-a-subprocess-timeout-in-scripts-run-codex-task-from-brief-py.md)
- GHI 5613: [Stop the commands that `codex exec` leaves running when it ends, in the programs that start Codex](../../issues/5613-stop-the-commands-that-codex-exec-leaves-running-when-it-ends-in-the-programs-that-start-codex.md)
- GHI 5657: [The tool-message-to-agent string collector reads a list that a `+` chain does not itself show as message text](../../issues/5657-the-tool-message-to-agent-string-collector-reads-a-list-built-from-a-local-plus-a-parameter-or-a-call-as-message-text.md)
- GHI 5841: [agy silently cuts a prompt longer than 191,985 bytes and exits 0, so the agy launchers refuse such prompts](../../issues/5841-agy-silently-cuts-a-prompt-longer-than-191-985-bytes-and-exits-0-so-the-agy-launchers-refuse-such-prompts.md)
