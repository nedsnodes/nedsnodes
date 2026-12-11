---
issue: "[Bash guard hooks dispatcher's timeout reader returns each guard's own timeout, not capped at the dispatcher's](https://github.com/nedsnodes/nedsnodes/issues/6575)"
---

# Bash guard hooks dispatcher's timeout reader returns each guard's own timeout, not capped at the dispatcher's

## What is wrong

Claude Code stops the Bash guard hooks dispatcher, `.claude/guard-hooks/bash-guard-hooks-dispatcher.py`, at the timeout `.claude/settings.json` registers for it. So a guard the dispatcher runs really has the shorter of two timeouts: its own, from the guard list `.claude/guard-hooks/bash-guard-hooks-dispatcher-guard-list.json`, and the dispatcher's.

The dispatcher's reader, `bash_pre_tool_use_hook_path_and_timeout_pairs_read_from_settings_with_each_dispatcher_guard_listed_in_its_place`, returns each guard's own timeout, uncapped. Only tests call it; the dispatcher does not use it at runtime.

Two guard tests still check their guard's timeout through it:

- `.claude/guard-hooks/git-worktree-remove-cold-read-record-and-sanity-check-record-ship-to-log-store-first-guard-hook-test.py`, line 646;
- `.claude/guard-hooks/search-file-argument-read-as-option-guard-hook-test.py`, line 645.

With the dispatcher's registered timeout set below a guard's budget, for example 15 seconds, both tests still pass, though Claude Code would stop the dispatcher before the guard answers. Reviewers reproduced this on pull request [Pinned-libraries install timeout test gives each Bash guard the shorter of its own and the dispatcher's timeout](https://github.com/nedsnodes/nedsnodes/pull/6460), in [review 6154374592](https://github.com/nedsnodes/nedsnodes/pull/6460#pullrequestreview-6154374592).

That pull request adds `nn-systems/general-tools/bash_pre_tool_use_hook_effective_timeouts__common.py`, whose `bash_pre_tool_use_hook_effective_timeouts_read_from_settings_returning_path_and_timeout_pairs` caps each guard's timeout at the dispatcher's, and gives a guard under a dispatcher registered without a timeout `None`. It moves two tests onto it: `nn-systems/general-tools/tests/python_libraries_pinned_requirements_install_if_missing_then_import__common__test.py` and `nn-systems/general-tools/tests/claude-code-bash-git-push-of-markdown-change-citation-checks-reminder-hook-test.py`. It leaves the two guard tests above, because both are guarded-files, and changing them needs the user's approval.

## What to do

Recommended: cap inside the dispatcher's own reader, so that no caller can get an uncapped timeout; then move the four tests back onto it, and delete the separate module and its test. The other way is to move the two guard tests onto the separate module and leave the dispatcher's reader as it is; it is smaller, but the next guard test may call the uncapped reader again.

Either way, add a test that gives the reader a settings dictionary whose dispatcher entry has `"timeout": 15`, and checks that a guard with a longer timeout comes back as 15.

The dispatcher and both guard tests are guarded-files, so the user chooses between the two ways and approves the edit, in an approval-walk of efficiency-master, the agent-seat that wrote pull request 6460. Start after pull request 6460 merges, since both ways build on what it adds.
