---
issue: "[Take the Mac's exact credential-file list when a Mac agent is online](https://github.com/nedsnodes/nedsnodes/issues/5996)"
---

# Take the Mac's exact credential-file list when a Mac agent is online

Filed from agent-seat fleet-restart-at-login's task list at a session-handoff; not yet vetted by the user.

## Task #911 of agent-seat fleet-restart-at-login: Take the Mac's exact credential-file list when a Mac agent is online

Moved here from that agent-seat's task list at a session-handoff.

From prime-intellect's task #252, handed over 2026-11-29 (item 7.2 of helper2's dispatcher-merge-test-systems walk); bare task numbers below are prime-intellect's. Source: nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/handover-2026-11-29/tasks-for-agent-controls-master.md

Replace the CREDENTIAL_DIRECTORIES folders, the macOS-only *.token/.env patterns and Steam/nedsmessenger folders with exact file paths: on ned-box the 16 found 2026-11-22 (plus daemon control.key and rdp-tls.key). The Mac list waits for a Mac agent. The operating notes keep "credential files" and point to the list. Background subagent, topic branch from main, pull request.
